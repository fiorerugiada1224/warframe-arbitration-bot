
import os
import json
import re
import time
import requests

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

# ==========================================
# 設定
# ==========================================

JST = ZoneInfo("Asia/Tokyo")

ARBITRATION_URL = "https://browse.wf/arbys.txt"

NODE_DATA_URL = (
    "https://raw.githubusercontent.com/"
    "WFCD/warframe-worldstate-data/master/data/solNodes.json"
)

SCHEDULE_HOURS = 168
MAX_RETRIES = 8

CIRCLE_NODES = {
    "Terrorem", "Munio", "Sinai", "Hyf",
    "Tyana Pass", "Ose", "Helene",
}

HEART_NODES = {
    "Alator", "Cinxia", "Odin",
    "Oestrus", "Callisto", "Io",
}

# ==========================================
# 日本語翻訳
# ==========================================

MISSION_TRANSLATIONS = {
    "Interception": "傍受",
    "Defection": "脱出",
    "Defense": "防衛",
    "Survival": "耐久",
    "Excavation": "発掘",
    "Disruption": "分裂",
    "Void Flood": "虚空洪流",
    "Void Cascade": "虚空カスケード",
    "Void Armageddon": "虚空アルマゲドン",
    "Infested Salvage": "感染回収",
    "Alchemy": "錬金術",
}

FACTION_TRANSLATIONS = {
    "Grineer": "グリニア",
    "Infested": "感染体",
    "Corpus": "コーパス",
    "Orokin": "オロキン",
    "The Murmur": "壁の中の者",
    "Sentient": "センティエント",
}

PLANET_TRANSLATIONS = {
    "Mercury": "水星",
    "Venus": "金星",
    "Earth": "地球",
    "Mars": "火星",
    "Phobos": "フォボス",
    "Deimos": "ダイモス",
    "Ceres": "セレス",
    "Jupiter": "木星",
    "Europa": "エウロパ",
    "Saturn": "土星",
    "Uranus": "天王星",
    "Neptune": "海王星",
    "Pluto": "冥王星",
    "Sedna": "セドナ",
    "Eris": "エリス",
    "Lua": "ルア",
    "Void": "Void",
    "Zariman": "ザリマン",
}

# ==========================================
# データ取得
# ==========================================

def download_text(url):
    response = requests.get(
        url,
        timeout=60,
        headers={"User-Agent": "Warframe-Arbitration-Bot"}
    )
    response.raise_for_status()
    return response.text


def download_json(url):
    response = requests.get(
        url,
        timeout=60,
        headers={"User-Agent": "Warframe-Arbitration-Bot"}
    )
    response.raise_for_status()
    return response.json()


# ==========================================
# ノード情報
# ==========================================

def load_node_data():
    print("ノード情報を取得しています...")
    data = download_json(NODE_DATA_URL)

    if not isinstance(data, dict):
        raise RuntimeError("ノード情報の形式が正しくありません。")

    print("取得したノード情報:", len(data))
    return data


def translate(value, dictionary):
    return dictionary.get(value, value)


def make_mission(node_id, node_data):
    if node_id not in node_data:
        raise RuntimeError(f"ノード情報が見つかりません: {node_id}")

    info = node_data[node_id]

    node_value = info.get("value", "")
    mission_type = info.get("type", "")
    faction = info.get("enemy", "")

    if not node_value or not mission_type or not faction:
        raise RuntimeError(f"ノード情報が不足しています: {node_id}")

    match = re.match(r"^(.+?)\s*\((.+?)\)$", node_value)

    if not match:
        raise RuntimeError(
            f"ノード名・惑星名を読み取れません: {node_id} / {node_value}"
        )

    node_name = match.group(1).strip()
    planet_name = match.group(2).strip()

    mission_jp = translate(mission_type, MISSION_TRANSLATIONS)
    faction_jp = translate(faction, FACTION_TRANSLATIONS)
    planet_jp = translate(planet_name, PLANET_TRANSLATIONS)

    mark = ""

    if node_name in CIRCLE_NODES:
        mark = "⭕️"
    elif node_name in HEART_NODES:
        mark = "♥️"

    mission = (
        f"{mission_jp} - {faction_jp} "
        f"@ {node_name}, {planet_jp}"
    )

    return mission, mark


# ==========================================
# 仲裁スケジュール取得
# ==========================================

def get_schedule_data(node_data):
    print("仲裁スケジュールを取得しています...")

    text = download_text(ARBITRATION_URL)

    now = datetime.now(JST)

    start_time = now.replace(
        minute=0,
        second=0,
        microsecond=0
    )

    end_time = start_time + timedelta(hours=SCHEDULE_HOURS)

    start_timestamp = int(start_time.timestamp())
    end_timestamp = int(end_time.timestamp())

    print("取得開始:", start_time)
    print("取得終了:", end_time)

    rows = []

    for line in text.splitlines():
        line = line.strip()

        if not line:
            continue

        parts = line.split(",", 1)

        if len(parts) != 2:
            continue

        try:
            timestamp = int(parts[0])
        except ValueError:
            continue

        node_id = parts[1].strip()

        if not (start_timestamp <= timestamp < end_timestamp):
            continue

        date_time = datetime.fromtimestamp(timestamp, JST)

        mission, mark = make_mission(node_id, node_data)

        time_text = date_time.strftime("%H:%M")

        if mark:
            time_text += f" {mark}"

        rows.append({
            "date": date_time.strftime("%Y-%m-%d"),
            "time": time_text,
            "mission": mission,
        })

    rows.sort(
        key=lambda row: (
            row["date"],
            row["time"]
        )
    )

    print("取得した予定数:", len(rows))

    dates = sorted({
        row["date"]
        for row in rows
    })

    print("取得した日付数:", len(dates))

    if len(rows) != SCHEDULE_HOURS:
        raise RuntimeError(
            "7日分の取得に失敗しました。"
            f"取得件数: {len(rows)}件。"
            "168件そろっていないため公開しません。"
        )

    if len(dates) < 7:
        raise RuntimeError(
            f"日付数が不足しています: {len(dates)}日"
        )

    return rows


# ==========================================
# Webサイト用データ作成
# ==========================================

def create_site(rows):
    os.makedirs("site", exist_ok=True)

    data = {
        "updated": datetime.now(JST).strftime("%Y-%m-%d %H:%M"),
        "schedule": rows,
    }

    output_path = "site/schedule.json"

    with open(output_path, "w", encoding="utf-8") as file:
        json.dump(
            data,
            file,
            ensure_ascii=False,
            indent=2
        )

    print("サイト用データを保存しました:", output_path)


# ==========================================
# Discord API・自動リトライ
# ==========================================

def discord_request(method, url, headers, payload=None):
    for attempt in range(MAX_RETRIES):
        try:
            response = requests.request(
                method,
                url,
                headers=headers,
                json=payload,
                timeout=60
            )
        except requests.RequestException:
            if attempt == MAX_RETRIES - 1:
                raise

            wait = min(5 * (attempt + 1), 60)
            print(f"通信エラー。{wait}秒待機します。")
            time.sleep(wait)
            continue

        if response.status_code == 429:
            try:
                retry_after = float(
                    response.json().get("retry_after", 5)
                )
            except (ValueError, TypeError):
                retry_after = 5

            wait = max(retry_after, 1) + 1

            print(
                f"Discord制限中。{wait:.1f}秒待機 "
                f"({attempt + 1}/{MAX_RETRIES})"
            )

            time.sleep(wait)
            continue

        if response.status_code in (500, 502, 503, 504):
            if attempt == MAX_RETRIES - 1:
                response.raise_for_status()

            wait = min(5 * (attempt + 1), 60)
            print(f"Discordサーバーエラー。{wait}秒待機")
            time.sleep(wait)
            continue

        response.raise_for_status()

        if response.content:
            return response.json()

        return {}

    raise RuntimeError("Discordへの再試行回数を超えました。")


# ==========================================
# Discord投稿
# 2つ目のサーバー専用
# ==========================================

def post_discord_thread(rows):
    token = os.environ.get("DISCORD_BOT_TOKEN")
    channel_id = os.environ.get("DISCORD_CHANNEL_ID_2")

    if not token:
        raise RuntimeError("DISCORD_BOT_TOKEN がありません。")

    if not channel_id:
        raise RuntimeError("DISCORD_CHANNEL_ID_2 がありません。")

    channel_id = channel_id.strip()

    api = "https://discord.com/api/v10"

    headers = {
        "Authorization": f"Bot {token}",
        "Content-Type": "application/json",
    }

    print("2つ目のサーバーへの投稿を開始します。")

    # 親メッセージ
    parent = discord_request(
        "POST",
        f"{api}/channels/{channel_id}/messages",
        headers,
        {
            "content": "📅 **Warframe 仲裁｜週間予定**\n日本時間・7日分"
        }
    )

    parent_id = parent["id"]

    # スレッド作成
    thread = discord_request(
        "POST",
        f"{api}/channels/{channel_id}/messages/{parent_id}/threads",
        headers,
        {
            "name": "Warframe 仲裁スケジュール",
            "auto_archive_duration": 1440,
        }
    )

    thread_id = thread["id"]

    # 日付ごとに投稿
    grouped = {}

    for row in rows:
        grouped.setdefault(row["date"], []).append(row)

    for date in sorted(grouped):
        lines = [f"**📅 {date}**"]

        for row in grouped[date]:
            lines.append(
                f"`{row['time']}`　{row['mission']}"
            )

        message = "\n".join(lines)

        discord_request(
            "POST",
            f"{api}/channels/{thread_id}/messages",
            headers,
            {"content": message}
        )

        print(f"{date} の投稿完了")

    print("2つ目のサーバーへの投稿が完了しました！")


# ==========================================
# メイン処理
# ==========================================

def main():
    print("Warframe 仲裁スケジュール取得開始")

    node_data = load_node_data()
    rows = get_schedule_data(node_data)

    create_site(rows)
    post_discord_thread(rows)

    print("正常に完了しました！")
    print("取得予定数:", len(rows))


if __name__ == "__main__":
    main()
