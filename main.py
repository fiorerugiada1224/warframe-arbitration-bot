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
# ティア色設定
# ==========================================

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
# 翻訳
# ==========================================

MISSION_TRANSLATIONS = {
    "Interception": "傍受",
    "Defection": "脱出",
    "Defense": "防衛",
    "Survival": "耐久",
    "Excavation": "発掘",
    "Disruption": "分裂",
    "Void Flood": "フラット",
    "Void Cascade": "カスケード",
    "Void Armageddon": "アルマゲドン",
    "Armageddon": "アルマゲドン",
    "Infested Salvage": "感染回収",
    "Alchemy": "錬金術",
    "Mirror Defense": "ミラー防衛",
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
    if not value:
        return "F"

    match = re.search(
        r"\b(EX|S|A\+|A-|A|B\+|B-|B|C|D|F)\b",
        str(value).upper()
    )

    return match.group(1) if match else "F"


def get_tier_data():
    print("仲裁ティア情報を取得しています...")

    try:
        text = get_response(TIER_URL).text

        text = re.sub(
            r"/\*.*?\*/",
            "",
            text,
            flags=re.DOTALL
        )

        text = re.sub(r"//.*", "", text)

        tiers = {}

        pattern = re.compile(
            r"""["']?([A-Za-z0-9 _-]+)["']?
            \s*:\s*
            ["'](EX|[SABCDF][+-]?)["']""",
            re.VERBOSE | re.IGNORECASE
        )

        for match in pattern.finditer(text):
            key = match.group(1).strip()
            tiers[key] = normalize_tier(match.group(2))

        print(f"取得したティア数: {len(tiers)}")

        return tiers

    except Exception as error:
        print(f"ティア情報取得エラー: {error}")
        print("取得できないティアはFとして扱います。")

        return {}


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
    mission_type = str(mission_type).strip()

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
# ノード情報の分解
# ==========================================

def get_node_location(node):
    value = str(node.get("value", ""))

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


def get_node_mark(node_name):
    if node_name in CIRCLE_NODES:
        return "⭕️"

    if node_name in HEART_NODES:
        return "♥️"

    return ""


def get_node_tier(node_id, node_name, tiers, mission_type):
    if "Armageddon" in mission_type:
        return "EX"

    if node_id in tiers:
        return normalize_tier(tiers[node_id])

    if node_name in tiers:
        return normalize_tier(tiers[node_name])

    return "F"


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

        mission_jp = translate_mission(mission_type)

        faction_jp = FACTION_TRANSLATIONS.get(
            faction,
            faction
        )

        planet_jp = PLANET_TRANSLATIONS.get(
            planet,
            planet
        )

        mark = get_node_mark(node_name)

        tier = get_node_tier(
            node_id,
            node_name,
            tiers,
            mission_type
        )

        # Cは除外
        if tier == "C":
            continue

        # 発掘・フラット・カスケードのFは除外
        if tier == "F" and mission_jp in {
            "発掘",
            "フラット",
            "カスケード",
        }:
            continue

        schedule.append({
            "timestamp": timestamp,
            "date": date_time.strftime("%Y-%m-%d"),
            "time": date_time.strftime("%H:%M"),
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

    print(f"表示対象データ数: {len(schedule)}")

    if not schedule:
        raise RuntimeError(
            "スケジュールが取得できませんでした。"
        )

    return schedule


# ==========================================
# Discord用表示
# ==========================================

def get_tier_badge(item):
    # マーク付きノードはティアに関係なく紫
    if item["mark"]:
        return "🟣"

    if item["tier"] in PURPLE_TIERS:
        return "🟣"

    if item["tier"] in CYAN_TIERS:
        return "🔹"

    return ""


def make_discord_line(item):
    mark = ""

    if item["mark"]:
        mark = f" {item['mark']}"

    badge = get_tier_badge(item)

    tier_text = item["tier"]

    if badge:
        tier_text = f"{badge} {tier_text}"

    # 1行目：時間・マーク・ミッション・ティア
    first_line = (
        f"**{item['time']}**{mark}　"
        f"**{item['mission_type']}**　"
        f"**{tier_text}**"
    )

    # 2行目：ノード・惑星
    location = item["node"]

    if item["planet"]:
        location += f" / {item['planet']}"

    second_line = f"　└ {location}"

    return first_line + "\n" + second_line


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
        "updated": datetime.now(JST).strftime(
            "%Y-%m-%d %H:%M"
        ),
        "schedule": []
    }

    for item in schedule:
        time_text = item["time"]

        if item["mark"]:
            time_text += " " + item["mark"]

        output["schedule"].append({
            "date": item["date"],
            "time": time_text,
            "mission": (
                f"{item['mission_type']} - "
                f"{item['faction']} - "
                f"{item['node']}, {item['planet']} "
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

    print(f"保存完了: {OUTPUT_FILE}")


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

    # 日付ごとに予定をまとめる
    grouped = {}

    for item in schedule:
        grouped.setdefault(
            item["date"],
            []
        ).append(item)

    # Discordの文字数制限に合わせて分割
    messages = []

    current_lines = []
    current_length = 0

    for date, entries in grouped.items():

        date_header = (
            f"**Warframe 仲裁｜{date}（日本時間）**"
        )

        header_length = len(date_header) + 2

        if current_length + header_length > 1800:
            if current_lines:
                messages.append(
                    "\n".join(current_lines).strip()
                )

            current_lines = []
            current_length = 0

        current_lines.append(date_header)
        current_lines.append("")

        current_length += header_length

        for item in entries:
            entry_text = make_discord_line(item)
            entry_length = len(entry_text) + 2

            if current_length + entry_length > 1800:

                messages.append(
                    "\n".join(current_lines).strip()
                )

                current_lines = [
                    f"**Warframe 仲裁｜{date}（続き）**",
                    ""
                ]

                current_length = sum(
                    len(line) + 1
                    for line in current_lines
                )

            current_lines.append(entry_text)
            current_lines.append("")

            current_length += entry_length

    # 最後の投稿を追加
    if current_lines:
        messages.append(
            "\n".join(current_lines).strip()
        )

    print(f"Discord投稿数: {len(messages)}")

    # 最初だけ通知、続きは通知なし
    for index, message in enumerate(messages):

        payload = {
            "content": message
        }

        if index > 0:
            # Discordの通知抑制フラグ
            payload["flags"] = 4096

        discord_request(
            "POST",
            f"/channels/{DISCORD_CHANNEL_ID}/messages",
            json=payload
        )

        print(
            f"Discord投稿完了: "
            f"{index + 1}/{len(messages)}"
        )

    print("Discord投稿がすべて完了しました。")


# ==========================================
# メイン
# ==========================================

def main():
    print("Warframe 仲裁スケジュール取得開始")

    nodes = get_node_data()

    tiers = get_tier_data()

    schedule = get_schedule_data(
        nodes,
        tiers
    )

    save_schedule_json(schedule)

    send_discord(schedule)

    print("すべての処理が完了しました。")


if __name__ == "__main__":
    main()
