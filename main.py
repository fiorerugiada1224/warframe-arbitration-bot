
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
DISCORD_CHANNEL_ID = os.getenv("DISCORD_CHANNEL_ID_2")

SCHEDULE_DAYS = 14
HOURS_PER_DAY = 24

OUTPUT_FILE = Path("site/schedule.json")

# ==========================================
# マーク設定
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
# 色設定
# ==========================================

ANSI_PURPLE = "\u001b[0;35m"
ANSI_CYAN = "\u001b[0;36m"
ANSI_RESET = "\u001b[0m"

PURPLE_TIERS = {
    "A+",
    "A",
    "A-",
    "S",
}

CYAN_TIERS = {
    "B+",
    "B",
    "B-",
    "EX",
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
    "Void Flood": "フラッド",
    "Void Cascade": "カスケード",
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
    "Void": "虚空",
    "Zariman": "ザリマン",
}

# ==========================================
# HTTP取得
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
# ノード情報取得
# ==========================================

def get_node_data():
    print("ノード情報を取得しています...")

    data = get_response(NODE_DATA_URL).json()

    print(f"取得したノード情報: {len(data)}")

    return data


# ==========================================
# ティア情報取得
# ==========================================

def normalize_tier(value):
    if not value:
        return "F"

    match = re.search(
        r"\b(EX|S|A\+|A-|A|B\+|B-|B|C|D|F)\b",
        str(value).upper()
    )

    if match:
        return match.group(1)

    return "F"


def get_tier_data():
    print("仲裁ティア情報を取得しています...")

    try:
        text = get_response(TIER_URL).text

        # JavaScriptコメントを除去
        text = re.sub(
            r"/\*.*?\*/",
            "",
            text,
            flags=re.DOTALL
        )

        text = re.sub(
            r"//.*",
            "",
            text
        )

        tiers = {}

        pattern = re.compile(
            r"""["']?([A-Za-z0-9 _-]+)["']?
            \s*:\s*
            ["'](EX|[SABCDF][+-]?)["']""",
            re.VERBOSE | re.IGNORECASE
        )

        for match in pattern.finditer(text):
            key = match.group(1).strip()
            value = normalize_tier(match.group(2))

            tiers[key] = value

        print(f"取得したティア数: {len(tiers)}")

        return tiers

    except Exception as error:
        print(f"ティア情報の取得に失敗: {error}")
        print("取得できないティアはFとして扱います。")

        return {}


# ==========================================
# 仲裁スケジュール取得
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

            if not node_id:
                continue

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
    mission_type = str(mission_type).strip()

    # Dark Sectorの文字を削除
    mission_type = re.sub(
        r"^Dark Sector\s+",
        "",
        mission_type,
        flags=re.IGNORECASE
    )

    # Void系のミッション名
    if mission_type in MISSION_TRANSLATIONS:
        return MISSION_TRANSLATIONS[mission_type]

    # Void Armageddonなどは上で処理済み
    return MISSION_TRANSLATIONS.get(
        mission_type,
        mission_type
    )


# ==========================================
# ノード名・惑星取得
# ==========================================

def get_node_location(node):
    value = str(node.get("value", ""))

    match = re.match(
        r"(.+?)\s*\((.+?)\)$",
        value
    )

    if match:
        node_name = match.group(1).strip()
        planet = match.group(2).strip()
    else:
        node_name = value.strip()
        planet = ""

    return node_name, planet


# ==========================================
# マーク取得
# ==========================================

def get_node_mark(node_name):
    if node_name in CIRCLE_NODES:
        return "⭕️"

    if node_name in HEART_NODES:
        return "♥️"

    return ""


# ==========================================
# ティア取得
# ==========================================

def get_node_tier(node_id, node_name, tiers, mission_type):
    # アルマゲドンはEX固定
    if "Armageddon" in mission_type:
        return "EX"

    # ノードIDで検索
    if node_id in tiers:
        return normalize_tier(tiers[node_id])

    # ノード名でも検索
    if node_name in tiers:
        return normalize_tier(tiers[node_name])

    # 見つからない場合はF
    return "F"


# ==========================================
# スケジュール作成
# ==========================================

def get_schedule_data(nodes, tiers):
    now = datetime.now(JST)

    # 次の正時から開始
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
            mission_type = "不明"

        if not faction:
            faction = "不明"

        # 翻訳
        mission_jp = translate_mission(mission_type)

        faction_jp = FACTION_TRANSLATIONS.get(
            faction,
            faction
        )

        planet_jp = PLANET_TRANSLATIONS.get(
            planet,
            planet
        )

        # マーク
        mark = get_node_mark(node_name)

        # ティア
        tier = get_node_tier(
            node_id,
            node_name,
            tiers,
            mission_type
        )

        # Cだけ除外
        if tier == "C":
            continue

        location = node_name

        if planet_jp:
            location += f", {planet_jp}"

        mission_text = (
            f"{mission_jp} - "
            f"{faction_jp} - "
            f"{location} "
            f"({tier})"
        )

        schedule.append({
            "timestamp": timestamp,
            "date": date_time.strftime("%Y-%m-%d"),
            "time": date_time.strftime("%H:%M"),
            "mark": mark,
            "tier": tier,
            "node": node_name,
            "mission": mission_text,
        })

    schedule.sort(
        key=lambda item: item["timestamp"]
    )

    print(f"表示対象データ数: {len(schedule)}")

    if not schedule:
        raise RuntimeError(
            "スケジュールが取得できませんでした。"
        )

    return schedule


# ==========================================
# サイト用JSON保存
# ==========================================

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
        time_text = item["time"]

        if item["mark"]:
            time_text += f" {item['mark']}"

        output["schedule"].append({
            "date": item["date"],
            "time": time_text,
            "mission": item["mission"],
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
# Discord色設定
# ==========================================

def get_line_color(item):
    # マーク付きはティアに関係なく紫
    if item["mark"]:
        return ANSI_PURPLE

    tier = item["tier"]

    if tier in PURPLE_TIERS:
        return ANSI_PURPLE

    if tier in CYAN_TIERS:
        return ANSI_CYAN

    # Fなどは通常色
    return ""


# ==========================================
# Discord投稿用文章
# ==========================================

def make_discord_line(item):
    time_text = item["time"]

    if item["mark"]:
        time_text += f" {item['mark']}"

    line = (
        f"{time_text} • "
        f"{item['mission']}"
    )

    color = get_line_color(item)

    if color:
        line = (
            f"{color}{line}{ANSI_RESET}"
        )

    return line


def make_discord_message(date, entries):
    lines = []

    lines.append(
        f"**Warframe 仲裁｜{date}（日本時間）**"
    )

    lines.append("```ansi")

    for item in entries:
        lines.append(
            make_discord_line(item)
        )

    lines.append("```")

    return "\n".join(lines)


# ==========================================
# Discord API
# ==========================================

def discord_request(method, endpoint, **kwargs):
    if not DISCORD_BOT_TOKEN:
        raise RuntimeError(
            "DISCORD_BOT_TOKEN が設定されていません。"
        )

    headers = {
        "Authorization": f"Bot {DISCORD_BOT_TOKEN}",
        "Content-Type": "application/json",
    }

    url = f"{DISCORD_API}{endpoint}"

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

            time.sleep(wait_time + 1)
            continue

        if response.status_code >= 500:
            time.sleep(3 + attempt)
            continue

        response.raise_for_status()

        if response.text:
            return response.json()

        return {}

    raise RuntimeError(
        "Discord APIの再試行回数を超えました。"
    )


# ==========================================
# Discord投稿
# ==========================================

def send_discord(schedule):
    print("Discord投稿を開始します...")

    if not DISCORD_CHANNEL_ID:
        raise RuntimeError(
            "DISCORD_CHANNEL_ID_2 が設定されていません。"
        )

    # 日付ごとにまとめる
    grouped = {}

    for item in schedule:
        grouped.setdefault(
            item["date"],
            []
        ).append(item)

    # 親メッセージ
    parent = discord_request(
        "POST",
        f"/channels/{DISCORD_CHANNEL_ID}/messages",
        json={
            "content": (
                "## Warframe 仲裁スケジュール\n"
                "週間予定｜日本時間\n"
                "14日分の予定を掲載しています。"
            )
        }
    )

    parent_id = parent["id"]

    # スレッド作成
    thread = discord_request(
        "POST",
        (
            f"/channels/{DISCORD_CHANNEL_ID}"
            f"/messages/{parent_id}/threads"
        ),
        json={
            "name": "Warframe 仲裁スケジュール",
            "auto_archive_duration": 10080,
        }
    )

    thread_id = thread["id"]

    print("Discordスレッドを作成しました。")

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
            f"Discord投稿完了: {date}"
        )

    print("Discord投稿完了")


# ==========================================
# メイン処理
# ==========================================

def main():
    print("Warframe 仲裁スケジュール取得開始")

    # ノード情報
    nodes = get_node_data()

    # ティア情報
    tiers = get_tier_data()

    # スケジュール作成
    schedule = get_schedule_data(
        nodes,
        tiers
    )

    # サイトJSON保存
    save_schedule_json(schedule)

    # Discord投稿
    send_discord(schedule)

    print("すべての処理が完了しました。")


if __name__ == "__main__":
    main()
