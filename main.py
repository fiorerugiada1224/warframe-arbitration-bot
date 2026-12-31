
import os
import re
import json
import time
import requests

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from pathlib import Path

# ==========================================
# 設定
# ==========================================

JST = ZoneInfo("Asia/Tokyo")

ARBITRATION_URL = "https://browse.wf/arbys.txt"

NODE_DATA_URL = (
    "https://raw.githubusercontent.com/"
    "WFCD/warframe-worldstate-data/master/data/solNodes.json"
)

TIER_URL = "https://browse.wf/supplemental-data/arbyTiers.js"

DISCORD_API = "https://discord.com/api/v10"

DISCORD_BOT_TOKEN = os.getenv("DISCORD_BOT_TOKEN")

# 最初のサーバー
DISCORD_CHANNEL_ID_1 = os.getenv("DISCORD_CHANNEL_ID")

# 現在のサーバー
DISCORD_CHANNEL_ID_2 = os.getenv("DISCORD_CHANNEL_ID_2")

DISCORD_CHANNEL_IDS = list(dict.fromkeys([
    x for x in [
        DISCORD_CHANNEL_ID_1,
        DISCORD_CHANNEL_ID_2
    ] if x
]))

SCHEDULE_DAYS = 14

OUTPUT_FILE = Path("site/schedule.json")

THREAD_NAME = "Warframe 仲裁スケジュール"

# Discord Embedカラー
EMBED_COLOR = 0x3498DB

# ==========================================
# ティア設定
# ==========================================

PURPLE_TIERS = {
    "SS", "S", "A+", "A", "A-"
}

CYAN_TIERS = {
    "B+", "B", "B-", "B", "EX"
}

# 表示対象外
EXCLUDED_TIERS = {
    "C", "F"
}

# ==========================================
# 除外ミッション
# ==========================================

EXCLUDED_MISSIONS = {
    "Excavation",
    "Defection",
    "Void Cascade",
    "Void Flood",
}

# ==========================================
# 特殊ノードマーク
# ==========================================

CIRCLE_NODES = {
    "Terrorem",
    "Munio",
    "Sinai",
    "Hyf",
    "Tyana Pass",
    "Ose",
    "Helene",
}

HEART_NODES = {
    "Alator",
    "Cinxia",
    "Odin",
    "Oestrus",
    "Callisto",
    "Io",
}

# ==========================================
# 翻訳
# ==========================================

MISSION_TRANSLATIONS = {
    "Interception": "傍受",
    "Defense": "防衛",
    "Survival": "耐久",
    "Disruption": "分裂",
    "Mirror Defense": "ミラー防衛",
    "Void Armageddon": "アルマゲドン",
    "Armageddon": "アルマゲドン",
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

# ==========================================
# HTTP
# ==========================================

def get_response(url):
    response = requests.get(
        url,
        timeout=30,
        headers={
            "User-Agent": "Warframe-Arbitration-Bot"
        }
    )

    response.raise_for_status()

    return response


# ==========================================
# ノード情報
# ==========================================

def get_node_data():

    print("ノード情報を取得しています...")

    data = get_response(NODE_DATA_URL).json()

    print(f"取得したノード情報: {len(data)}")

    return data


# ==========================================
# ティア情報
# ==========================================

def normalize_tier(value):

    if value is None:
        return None

    value = str(value).strip().upper()

    match = re.fullmatch(
        r"EX|SS|S|A\+|A-|A|B\+|B-|B|C|D|F",
        value
    )

    return match.group(0) if match else None


def get_tier_data():

    print("仲裁ティア情報を取得しています...")

    try:

        text = get_response(TIER_URL).text

        # コメント除去
        text = re.sub(
            r"/\*.*?\*/",
            "",
            text,
            flags=re.DOTALL
        )

        text = re.sub(
            r"(?m)^\s*//.*$",
            "",
            text
        )

        tiers = {}

        # JavaScriptオブジェクトのキーと値を取得
        pattern = re.compile(
            r"""["']?([A-Za-z0-9_-]+)["']?
            \s*:\s*
            ["'](EX|SS|S|A\+|A-|A|B\+|B-|B|C|D|F)["']""",
            re.VERBOSE | re.IGNORECASE
        )

        for match in pattern.finditer(text):

            node_id = match.group(1).strip()

            tier = normalize_tier(
                match.group(2)
            )

            if tier:
                tiers[node_id] = tier

        if not tiers:
            raise RuntimeError(
                "ティアデータを解析できませんでした。"
            )

        print(f"取得したティア数: {len(tiers)}")

        return tiers

    except Exception as error:

        print(f"ティア取得エラー: {error}")

        # ティアが取得できない状態で
        # F扱いにして投稿しない
        raise RuntimeError(
            "ティアデータを取得できないため処理を中止します。"
        )


# ==========================================
# 仲裁データ
# ==========================================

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


# ==========================================
# ミッション翻訳
# ==========================================

def translate_mission(mission_type):

    mission_type = str(
        mission_type
    ).strip()

    mission_type = re.sub(
        r"^Dark Sector\s+",
        "",
        mission_type,
        flags=re.IGNORECASE
    )

    return MISSION_TRANSLATIONS.get(
        mission_type,
        mission_type
    )


# ==========================================
# ノード情報分解
# ==========================================

def get_node_location(node):

    value = str(
        node.get("value", "")
    )

    match = re.match(
        r"(.+?)\s*\((.+?)\)$",
        value
    )

    if match:

        return (
            match.group(1).strip(),
            match.group(2).strip()
        )

    return value.strip(), ""


# ==========================================
# 特殊マーク
# ==========================================

def get_node_mark(node_name):

    if node_name in CIRCLE_NODES:
        return "⭕"

    if node_name in HEART_NODES:
        return "♥"

    return ""


# ==========================================
# ティア判定
# ==========================================

def get_node_tier(
    node_id,
    node_name,
    tiers,
    mission_type
):

    # アルマゲドンはEX固定
    if "Armageddon" in mission_type:
        return "EX"

    # ノードIDを最優先
    if node_id in tiers:

        return normalize_tier(
            tiers[node_id]
        )

    # ノード名による照合
    if node_name in tiers:

        return normalize_tier(
            tiers[node_name]
        )

    # 不明なものをFにしない
    return None


# ==========================================
# スケジュール作成
# ==========================================

def get_schedule_data(nodes, tiers):

    now = datetime.now(JST)

    start = now.replace(
        minute=0,
        second=0,
        microsecond=0
    )

    if now.minute > 0 or now.second > 0:
        start += timedelta(hours=1)

    end = start + timedelta(
        days=SCHEDULE_DAYS
    )

    print(f"取得開始: {start}")
    print(f"取得終了: {end}")

    raw_entries = get_arbitration_data()

    schedule = []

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

        mission_type = str(
            node.get("type", "")
        ).strip()

        faction = str(
            node.get("enemy", "")
        ).strip()

        if not mission_type:
            continue

        if mission_type in EXCLUDED_MISSIONS:
            continue

        mission_jp = translate_mission(
            mission_type
        )

        faction_jp = FACTION_TRANSLATIONS.get(
            faction,
            faction
        )

        planet_jp = PLANET_TRANSLATIONS.get(
            planet,
            planet
        )

        # ティア取得
        tier = get_node_tier(
            node_id,
            node_name,
            tiers,
            mission_type
        )

        # 判定できないものは除外
        if tier is None:

            print(
                f"ティア未判定のため除外: "
                f"{node_name} ({node_id})"
            )

            continue

        # C・Fは除外
        if tier in EXCLUDED_TIERS:

            continue

        mark = get_node_mark(
            node_name
        )

        schedule.append({

            "timestamp": timestamp,

            "date": date_time.strftime(
                "%Y-%m-%d"
            ),

            "time": date_time.strftime(
                "%H"
            ),

            "mark": mark,

            "tier": tier,

            "node": node_name,

            "planet": planet_jp,

            "mission_type": mission_jp,

            "faction": faction_jp,

        })

    schedule.sort(
        key=lambda item: item["timestamp"]
    )

    print(
        f"表示対象データ数: {len(schedule)}"
    )

    if not schedule:

        raise RuntimeError(
            "表示対象のスケジュールがありません。"
        )

    return schedule


# ==========================================
# ティア表示
# ==========================================

def get_tier_mark(tier):

    if tier in PURPLE_TIERS:
        return "🟣"

    if tier in CYAN_TIERS:
        return "🔹"

    return "▫️"


# ==========================================
# Discord用1行表示
# ==========================================

def make_discord_line(item):

    time_text = (
        f"{item['time']}時"
    )

    mission = item["mission_type"]

    faction = item["faction"]

    node = item["node"]

    planet = item["planet"]

    tier = item["tier"]

    mark = item["mark"]

    tier_mark = get_tier_mark(
        tier
    )

    line = (
        f"{time_text}・"
        f"{mission} - "
        f"{faction} - "
        f"{node}, {planet} "
        f"({tier})"
    )

    if mark:
        line += f" {mark}"
    else:
        line += f" {tier_mark}"

    return line


# ==========================================
# 日付表示
# ==========================================

WEEKDAYS = [
    "月",
    "火",
    "水",
    "木",
    "金",
    "土",
    "日",
]


def make_discord_embed(date, entries):

    date_obj = datetime.strptime(
        date,
        "%Y-%m-%d"
    )

    date_title = (
        f"{date_obj.month}/{date_obj.day}"
        f"（{WEEKDAYS[date_obj.weekday()]}）"
    )

    lines = []

    # EX注意書き
    if any(
        item["tier"] == "EX"
        for item in entries
    ):

        lines.append(
            "※注意：EXは、超高難易度かつ"
            "方法が大きく異なります。"
            "攻略情報を【自身】で確認してから挑戦してください。"
        )

        lines.append("")

    for item in entries:

        lines.append(
            make_discord_line(item)
        )

    description = "\n".join(
        lines
    )

    if len(description) > 4000:

        raise RuntimeError(
            f"{date} の投稿が長すぎます。"
        )

    return {

        "title": date_title,

        "description": description,

        "color": EMBED_COLOR,

    }


# ==========================================
# サイト用JSON
# ==========================================

def save_schedule_json(schedule):

    print("サイト用JSONを保存しています...")

    OUTPUT_FILE.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    output = {

        "updated": datetime.now(
            JST
        ).strftime(
            "%Y-%m-%d %H:%M"
        ),

        "schedule": []

    }

    for item in schedule:

        output["schedule"].append({

            "date": item["date"],

            "time": item["time"] + "時",

            "mission": (
                f"{item['mission_type']} - "
                f"{item['faction']} - "
                f"{item['node']}, "
                f"{item['planet']} "
                f"({item['tier']})"
            ),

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

    print(
        f"保存完了: {OUTPUT_FILE}"
    )


# ==========================================
# Discord API
# ==========================================

def discord_request(
    method,
    endpoint,
    **kwargs
):

    if not DISCORD_BOT_TOKEN:

        raise RuntimeError(
            "DISCORD_BOT_TOKEN が設定されていません。"
        )

    headers = {

        "Authorization": (
            f"Bot {DISCORD_BOT_TOKEN}"
        ),

        "Content-Type": "application/json",

    }

    url = (
        f"{DISCORD_API}{endpoint}"
    )

    for attempt in range(8):

        response = requests.request(
            method,
            url,
            headers=headers,
            timeout=30,
            **kwargs
        )

        if response.status_code == 429:

            try:

                wait_time = float(
                    response.json().get(
                        "retry_after",
                        5
                    )
                )

            except Exception:

                wait_time = 5

            print(
                f"Discord制限中。{wait_time}秒待機"
            )

            time.sleep(
                wait_time + 1
            )

            continue

        if response.status_code >= 500:

            time.sleep(
                3 + attempt
            )

            continue

        if (
            response.status_code == 404
            and method == "DELETE"
        ):

            return {}

        response.raise_for_status()

        if response.text:

            return response.json()

        return {}

    raise RuntimeError(
        "Discord APIの再試行回数を超えました。"
    )


# ==========================================
# Bot情報
# ==========================================

def get_bot_user_id():

    user = discord_request(
        "GET",
        "/users/@me"
    )

    return user["id"]


# ==========================================
# 既存スレッド取得
# ==========================================

def get_existing_arbitration_threads(
    channel_id,
    bot_user_id
):

    print(
        f"既存スレッド確認: {channel_id}"
    )

    channel = discord_request(
        "GET",
        f"/channels/{channel_id}"
    )

    guild_id = channel.get(
        "guild_id"
    )

    if not guild_id:

        raise RuntimeError(
            f"サーバーID取得失敗: {channel_id}"
        )

    threads = {}

    # アクティブスレッド
    active = discord_request(
        "GET",
        f"/guilds/{guild_id}/threads/active"
    )

    for thread in active.get(
        "threads",
        []
    ):

        threads[thread["id"]] = thread

    # アーカイブ済み公開スレッド
    archived = discord_request(
        "GET",
        f"/channels/{channel_id}/threads/archived/public",
        params={
            "limit": 100
        }
    )

    for thread in archived.get(
        "threads",
        []
    ):

        threads[thread["id"]] = thread

    targets = []

    for thread in threads.values():

        if (
            thread.get("owner_id") == bot_user_id
            and thread.get("name") == THREAD_NAME
            and thread.get("parent_id") == channel_id
        ):

            targets.append({
                "thread_id": thread["id"]
            })

    print(
        f"削除対象スレッド: {len(targets)}"
    )

    return targets


# ==========================================
# 古いスレッド削除
# ==========================================

def delete_old_arbitration_threads(
    channel_id,
    threads
):

    print(
        f"古いスレッド整理: {channel_id}"
    )

    for thread in threads:

        thread_id = thread["thread_id"]

        print(
            f"削除: {thread_id}"
        )

        # スレッド削除
        discord_request(
            "DELETE",
            f"/channels/{thread_id}"
        )

        # 親投稿削除
        # メッセージから作成したスレッドは
        # スレッドIDと親メッセージIDが同じ
        discord_request(
            "DELETE",
            (
                f"/channels/{channel_id}"
                f"/messages/{thread_id}"
            )
        )

    print("古いスレッド整理完了")


# ==========================================
# Discord投稿
# ==========================================

def send_discord_to_channel(
    channel_id,
    schedule,
    bot_user_id
):

    print(
        f"Discord投稿開始: {channel_id}"
    )

    # 投稿前に古いスレッドを確認
    old_threads = get_existing_arbitration_threads(
        channel_id,
        bot_user_id
    )

    grouped = {}

    for item in schedule:

        grouped.setdefault(
            item["date"],
            []
        ).append(item)

    # 親投稿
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
        f"スレッド作成完了: {thread_id}"
    )

    # 日付ごとにEmbed投稿
    for date, entries in grouped.items():

        embed = make_discord_embed(
            date,
            entries
        )

        discord_request(
            "POST",
            f"/channels/{thread_id}/messages",
            json={

                "embeds": [
                    embed
                ]

            }
        )

        print(
            f"投稿完了: {date}"
        )

    print(
        "新しいスケジュール投稿完了"
    )

    # 新しい投稿成功後に古い投稿を整理
    delete_old_arbitration_threads(
        channel_id,
        old_threads
    )

    print(
        f"サーバー投稿・整理完了: {channel_id}"
    )


# ==========================================
# 2サーバー投稿
# ==========================================

def send_discord(schedule):

    print(
        "Discord投稿を開始します..."
    )

    if not DISCORD_BOT_TOKEN:

        raise RuntimeError(
            "DISCORD_BOT_TOKEN がありません。"
        )

    if len(DISCORD_CHANNEL_IDS) != 2:

        raise RuntimeError(
            "DISCORD_CHANNEL_ID と "
            "DISCORD_CHANNEL_ID_2 の"
            "2つを設定してください。"
        )

    bot_user_id = get_bot_user_id()

    for index, channel_id in enumerate(
        DISCORD_CHANNEL_IDS,
        start=1
    ):

        print(
            f"投稿先 {index}/2"
        )

        send_discord_to_channel(
            channel_id,
            schedule,
            bot_user_id
        )

    print(
        "2サーバーへの投稿が完了しました。"
    )


# ==========================================
# メイン
# ==========================================

def main():

    print(
        "Warframe 仲裁スケジュール取得開始"
    )

    # ノード情報
    nodes = get_node_data()

    # ティア情報
    tiers = get_tier_data()

    # スケジュール
    schedule = get_schedule_data(
        nodes,
        tiers
    )

    # JSON保存
    save_schedule_json(
        schedule
    )

    # Discord投稿
    send_discord(
        schedule
    )

    print(
        "すべての処理が完了しました。"
    )


if __name__ == "__main__":

    try:

        main()

    except Exception as error:

        print(
            f"処理エラー: {error}"
        )

        raise
