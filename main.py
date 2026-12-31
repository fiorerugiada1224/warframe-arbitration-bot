
import os
import re
import json
import time
import requests

from pathlib import Path
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo


# =========================================================
# 基本設定
# =========================================================

JST = ZoneInfo("Asia/Tokyo")

ARBITRATION_URL = "https://browse.wf/arbys.txt"

NODE_DATA_URL = (
    "https://raw.githubusercontent.com/"
    "WFCD/warframe-worldstate-data/master/data/solNodes.json"
)

TIER_URL = "https://browse.wf/supplemental-data/arbyTiers.js"

DISCORD_API = "https://discord.com/api/v10"

BOT_TOKEN = os.getenv("DISCORD_BOT_TOKEN")

# 投稿先チャンネルID。2つ目が不要なら空欄でOK
CHANNEL_IDS = [
    os.getenv("DISCORD_CHANNEL_ID"),
    os.getenv("DISCORD_CHANNEL_ID_2"),
]

SCHEDULE_DAYS = 14
OUTPUT_FILE = Path("site/schedule.json")

THREAD_NAME = "Warframe 仲裁スケジュール"

REQUEST_TIMEOUT = 30


# =========================================================
# 表示対象ティア
# =========================================================

ALLOWED_TIERS = {"SS", "A", "B", "EX"}

RED_TIERS = {"SS", "A"}

# A+/A-、B+/B-はそれぞれA/Bにまとめる
TIER_NORMALIZE = {
    "SS": "SS",
    "S": "S",
    "A+": "A",
    "A": "A",
    "A-": "A",
    "B+": "B",
    "B": "B",
    "B-": "B",
    "EX": "EX",
    "C": "C",
    "D": "D",
    "F": "F",
}


# =========================================================
# 除外ミッション
# =========================================================

EXCLUDED_MISSIONS = {
    "Excavation",
    "Defection",
    "Void Cascade",
    "Void Flood",
}


# =========================================================
# 翻訳
# =========================================================

MISSION_TRANSLATIONS = {
    "Interception": "傍受",
    "Defense": "防衛",
    "Survival": "耐久",
    "Disruption": "分裂",
    "Void Armageddon": "アルマゲドン",
    "Armageddon": "アルマゲドン",
    "Infested Salvage": "感染回収",
    "Alchemy": "錬金術",
    "Mobile Defense": "機動防衛",
    "Assassination": "抹殺",
    "Spy": "潜入",
    "Rescue": "救出",
    "Sabotage": "妨害",
    "Exterminate": "掃滅",
    "Capture": "確保",
    "Hijack": "ハイジャック",
}

FACTION_TRANSLATIONS = {
    "Grineer": "グリニア",
    "Infested": "感染体",
    "Corpus": "コーパス",
    "Orokin": "オロキン",
    "The Murmur": "壁の中の者",
    "Sentient": "センティエント",
    "Crossfire": "クロスファイア",
}

PLANET_TRANSLATIONS = {
    "Mercury": "水星",
    "Venus": "金星",
    "Earth": "地球",
    "Mars": "火星",
    "Phobos": "フォボス",
    "Deimos": "ダイモス",
    "Ceres": "ケレス",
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


# =========================================================
# HTTP
# =========================================================

def get_response(url):
    response = requests.get(
        url,
        timeout=REQUEST_TIMEOUT,
        headers={
            "User-Agent": "Warframe-Arbitration-Bot/1.0"
        }
    )
    response.raise_for_status()
    return response


# =========================================================
# ティア正規化
# =========================================================

def normalize_tier(value):
    if value is None:
        return None

    text = str(value).strip().upper()

    match = re.search(
        r"(?<![A-Z])(SS|EX|A[+-]?|B[+-]?|S|C|D|F)(?![A-Z])",
        text
    )

    if not match:
        return None

    tier = match.group(1)

    return TIER_NORMALIZE.get(tier)


# =========================================================
# ノード情報取得
# =========================================================

def get_node_data():
    print("ノード情報を取得しています...")

    data = get_response(NODE_DATA_URL).json()

    print(f"取得したノード数: {len(data)}")

    return data


# =========================================================
# ティア情報取得
# =========================================================

def get_tier_data():
    print("仲裁ティア情報を取得しています...")

    text = get_response(TIER_URL).text

    # コメントを削除
    text = re.sub(
        r"/\*.*?\*/",
        "",
        text,
        flags=re.DOTALL
    )

    text = re.sub(
        r"^\s*//.*$",
        "",
        text,
        flags=re.MULTILINE
    )

    tiers = {}

    # JavaScript内のキーとティア値を取得
    pattern = re.compile(
        r"""["']?([A-Za-z0-9 _-]+)["']?\s*:\s*["'](SS|EX|A[+-]?|B[+-]?|S|C|D|F)["']""",
        re.IGNORECASE
    )

    for match in pattern.finditer(text):
        key = match.group(1).strip()
        tier = normalize_tier(match.group(2))

        if key and tier:
            tiers[key] = tier

    print(f"取得したティア数: {len(tiers)}")

    if not tiers:
        raise RuntimeError(
            "ティア情報を読み取れませんでした。"
            "データ形式を確認してください。"
        )

    return tiers


# =========================================================
# 仲裁スケジュール取得
# =========================================================

def get_arbitration_data():
    print("仲裁スケジュールを取得しています...")

    text = get_response(ARBITRATION_URL).text

    entries = []

    for line in text.splitlines():
        line = line.strip()

        if not line or "," not in line:
            continue

        parts = line.split(",", 1)

        try:
            timestamp = int(parts[0].strip())
            node_id = parts[1].strip()

            if timestamp > 100000000000:
                timestamp //= 1000

            if node_id:
                entries.append({
                    "timestamp": timestamp,
                    "node_id": node_id,
                })

        except (ValueError, IndexError):
            continue

    print(f"取得したスケジュール数: {len(entries)}")

    return entries


# =========================================================
# ノード名・惑星名
# =========================================================

def get_node_location(node):
    value = str(node.get("value", "")).strip()

    match = re.match(
        r"(.+?)\s*\((.+?)\)$",
        value
    )

    if match:
        return (
            match.group(1).strip(),
            match.group(2).strip()
        )

    return value, ""


# =========================================================
# ミッション名
# =========================================================

def normalize_mission_name(value):
    value = str(value).strip()

    # Dark Sector表記を通常ミッション名にする
    value = re.sub(
        r"^Dark Sector\s+",
        "",
        value,
        flags=re.IGNORECASE
    )

    return value


def translate_mission(value):
    value = normalize_mission_name(value)

    return MISSION_TRANSLATIONS.get(
        value,
        value
    )


# =========================================================
# ティア判定
# =========================================================

def get_node_tier(node_id, node_name, tiers, mission_type):

    # アルマゲドンはEX固定
    if "Armageddon" in mission_type:
        return "EX"

    # ノードIDを優先
    if node_id in tiers:
        return tiers[node_id]

    # ノード名で検索
    if node_name in tiers:
        return tiers[node_name]

    return None


# =========================================================
# スケジュール作成
# =========================================================

def get_schedule_data(nodes, tiers):

    now = datetime.now(JST)

    start = now.replace(
        minute=0,
        second=0,
        microsecond=0
    )

    if now.minute > 0 or now.second > 0:
        start += timedelta(hours=1)

    end = start + timedelta(days=SCHEDULE_DAYS)

    print(f"取得開始: {start}")
    print(f"取得終了: {end}")

    raw_entries = get_arbitration_data()

    schedule = []

    excluded_count = 0
    unknown_count = 0
    tier_count = {}

    for entry in raw_entries:

        timestamp = entry["timestamp"]
        node_id = entry["node_id"]

        date_time = datetime.fromtimestamp(
            timestamp,
            JST
        )

        if date_time < start or date_time >= end:
            continue

        node = nodes.get(node_id)

        if not node:
            print(f"ノード情報なし: {node_id}")
            continue

        node_name, planet = get_node_location(node)

        mission_type = normalize_mission_name(
            node.get("type", "")
        )

        faction = str(
            node.get("enemy", "")
        ).strip()

        # 不要ミッションを除外
        if mission_type in EXCLUDED_MISSIONS:
            excluded_count += 1
            continue

        tier = get_node_tier(
            node_id,
            node_name,
            tiers,
            mission_type
        )

        # ティア不明は表示しない
        if tier is None:
            unknown_count += 1
            print(
                f"ティア未判定のため除外: "
                f"{node_name} / {mission_type} / {node_id}"
            )
            continue

        # SS・A・B・EX以外は表示しない
        if tier not in ALLOWED_TIERS:
            excluded_count += 1
            continue

        faction_jp = FACTION_TRANSLATIONS.get(
            faction,
            faction or "不明"
        )

        planet_jp = PLANET_TRANSLATIONS.get(
            planet,
            planet
        )

        schedule.append({
            "timestamp": timestamp,
            "date": date_time.strftime("%Y-%m-%d"),
            "time": date_time.strftime("%H:%M"),
            "tier": tier,
            "node": node_name,
            "planet": planet_jp,
            "mission_type": translate_mission(mission_type),
            "faction": faction_jp,
        })

        tier_count[tier] = tier_count.get(tier, 0) + 1

    schedule.sort(
        key=lambda item: item["timestamp"]
    )

    print("--------------------------------")
    print(f"表示対象: {len(schedule)}")
    print(f"除外: {excluded_count}")
    print(f"ティア未判定: {unknown_count}")
    print(f"ティア内訳: {tier_count}")
    print("--------------------------------")

    if not schedule:
        raise RuntimeError(
            "表示対象のスケジュールがありません。"
        )

    return schedule


# =========================================================
# Discord表示
# =========================================================

def make_discord_line(item):

    tier = item["tier"]

    # SS・Aは赤文字＋赤いハート
    if tier in RED_TIERS:
        first_line = (
            f"\u001b[0;31m"
            f"{item['time']}  "
            f"{item['mission_type']}  "
            f"({tier}) 💓"
            f"\u001b[0m"
        )

    # B・EXは通常表示
    else:
        first_line = (
            f"{item['time']}  "
            f"{item['mission_type']}  "
            f"({tier})"
        )

    location = item["node"]

    if item["planet"]:
        location += f" / {item['planet']}"

    second_line = f"       {location}"

    return first_line + "\n" + second_line


def make_discord_message(date, entries):

    lines = [
        f"**Warframe 仲裁｜{date}（日本時間）**",
        "```ansi",
    ]

    for item in entries:
        lines.append(make_discord_line(item))
        lines.append("")

    lines.append("```")

    return "\n".join(lines)


# =========================================================
# サイト用JSON
# =========================================================

def save_schedule_json(schedule):

    print("サイト用JSONを保存しています...")

    OUTPUT_FILE.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    output = {
        "updated": datetime.now(JST).strftime(
            "%Y-%m-%d %H:%M"
        ),
        "schedule": []
    }

    for item in schedule:

        output["schedule"].append({
            "date": item["date"],
            "time": item["time"],
            "mission": (
                f"{item['mission_type']} - "
                f"{item['faction']} - "
                f"{item['node']}, "
                f"{item['planet']} "
                f"({item['tier']})"
            ),
            "tier": item["tier"],
        })

    with open(
        OUTPUT_FILE,
        "w",
        encoding="utf-8"
    ) as file:

        json.dump(
            output,
            file,
            ensure_ascii=False,
            indent=2
        )

    print(f"保存完了: {OUTPUT_FILE}")


# =========================================================
# Discord API
# =========================================================

def discord_request(method, endpoint, **kwargs):

    if not BOT_TOKEN:
        raise RuntimeError(
            "DISCORD_BOT_TOKEN が設定されていません。"
        )

    headers = {
        "Authorization": f"Bot {BOT_TOKEN}",
        "Content-Type": "application/json",
    }

    url = f"{DISCORD_API}{endpoint}"

    for attempt in range(8):

        response = requests.request(
            method,
            url,
            headers=headers,
            timeout=REQUEST_TIMEOUT,
            **kwargs
        )

        if response.status_code == 429:

            try:
                wait_time = float(
                    response.json().get("retry_after", 5)
                )
            except Exception:
                wait_time = 5

            print(
                f"Discord制限中。{wait_time}秒待機"
            )

            time.sleep(wait_time + 1)
            continue

        if response.status_code >= 500:
            print(
                f"Discordサーバーエラー: "
                f"{response.status_code}"
            )

            time.sleep(3 + attempt)
            continue

        response.raise_for_status()

        if response.text:
            return response.json()

        return {}

    raise RuntimeError(
        "Discord APIの再試行回数を超えました。"
    )


# =========================================================
# Discordスレッド整理
# =========================================================

def archive_old_threads(channel_id):

    print("既存スレッドを確認しています...")

    try:
        result = discord_request(
            "GET",
            f"/channels/{channel_id}/threads/active"
        )

        threads = result.get("threads", [])

        old_threads = [
            thread for thread in threads
            if thread.get("name") == THREAD_NAME
        ]

        print(
            f"整理対象スレッド: {len(old_threads)}"
        )

        for thread in old_threads:

            thread_id = thread["id"]

            try:
                discord_request(
                    "PATCH",
                    f"/channels/{thread_id}",
                    json={
                        "archived": True
                    }
                )

                print(
                    f"古いスレッドをアーカイブ: {thread_id}"
                )

            except requests.exceptions.HTTPError as error:
                print(
                    f"スレッド整理失敗: {thread_id} "
                    f"{error}"
                )

            except Exception as error:
                print(
                    f"スレッド整理エラー: {error}"
                )

    except Exception as error:
        print(
            f"既存スレッド確認失敗: {error}"
        )


# =========================================================
# Discord投稿
# =========================================================

def send_discord_to_channel(channel_id, grouped):

    print(f"Discord投稿開始: {channel_id}")

    # 古いスレッドを整理
    archive_old_threads(channel_id)

    # 親メッセージ作成
    parent = discord_request(
        "POST",
        f"/channels/{channel_id}/messages",
        json={
            "content": (
                "## Warframe 仲裁スケジュール\n"
                "14日分の予定｜日本時間"
            )
        }
    )

    parent_id = parent["id"]

    # スレッド作成
    thread = discord_request(
        "POST",
        (
            f"/channels/{channel_id}"
            f"/messages/{parent_id}/threads"
        ),
        json={
            "name": THREAD_NAME,
            "auto_archive_duration": 10080,
        }
    )

    thread_id = thread["id"]

    print(
        f"スレッド作成成功: {thread_id}"
    )

    # 日付ごとに投稿
    for date, entries in grouped.items():

        message = make_discord_message(
            date,
            entries
        )

        discord_request(
            "POST",
            f"/channels/{thread_id}/messages",
            json={
                "content": message
            }
        )

        print(
            f"投稿完了: {date}"
        )

    print(
        f"Discord投稿完了: {channel_id}"
    )


def send_discord(schedule):

    print("Discord投稿開始")

    grouped = {}

    for item in schedule:

        grouped.setdefault(
            item["date"],
            []
        ).append(item)

    channel_ids = list(dict.fromkeys(
        channel_id
        for channel_id in CHANNEL_IDS
        if channel_id
    ))

    if not channel_ids:
        raise RuntimeError(
            "投稿先チャンネルIDが設定されていません。"
        )

    errors = []

    for index, channel_id in enumerate(
        channel_ids,
        start=1
    ):

        print(
            f"投稿先 {index}/{len(channel_ids)}"
        )

        try:
            send_discord_to_channel(
                channel_id,
                grouped
            )

        except Exception as error:

            print(
                f"投稿先 {index} でエラー: {error}"
            )

            errors.append({
                "channel": channel_id,
                "error": str(error),
            })

            # 片方が失敗しても次のサーバーへ進む
            continue

    if errors:
        print("一部のDiscord投稿に失敗しました。")

        for error in errors:
            print(
                f"{error['channel']}: {error['error']}"
            )

        raise RuntimeError(
            "Discord投稿先の一部で失敗しました。"
            "ログを確認してください。"
        )


# =========================================================
# メイン
# =========================================================

def main():

    print("================================")
    print("Warframe 仲裁スケジュール取得開始")
    print("================================")

    nodes = get_node_data()

    tiers = get_tier_data()

    schedule = get_schedule_data(
        nodes,
        tiers
    )

    save_schedule_json(schedule)

    send_discord(schedule)

    print("================================")
    print("すべての処理が完了しました。")
    print("================================")


if __name__ == "__main__":
    main()
