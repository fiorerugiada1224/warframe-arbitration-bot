
import os
import re
import json
import time
import requests

from datetime import datetime, timedelta, timezone
from collections import defaultdict

# =========================================================
# 設定
# =========================================================

JST = timezone(timedelta(hours=9))

ARBITRATION_URL = "https://browse.wf/arbys.txt"
NODE_DATA_URL = (
    "https://raw.githubusercontent.com/"
    "WFCD/warframe-worldstate-data/master/data/solNodes.json"
)

DISCORD_API = "https://discord.com/api/v10"

BOT_TOKEN = os.getenv("DISCORD_BOT_TOKEN", "")

CHANNEL_IDS = [
    os.getenv("DISCORD_CHANNEL_ID", ""),
    os.getenv("DISCORD_CHANNEL_ID_2", ""),
]

CHANNEL_IDS = list(dict.fromkeys(
    channel_id.strip()
    for channel_id in CHANNEL_IDS
    if channel_id and channel_id.strip()
))

OUTPUT_DIR = "site"
OUTPUT_FILE = os.path.join(OUTPUT_DIR, "schedule.json")

THREAD_NAME = "Warframe 仲裁スケジュール"

DAYS_TO_SHOW = 14

REQUEST_TIMEOUT = 30

# =========================================================
# Discord ANSIカラー
# =========================================================

RESET = "\033[0m"

BLUE = "\033[34m"
RED = "\033[31m"
WHITE = "\033[37m"

# =========================================================
# ティア固定設定
# =========================================================

TIER_A = {
    "Helene",
    "Odin",
    "Ose",
    "Hyf",
    "Taranis",
    "Kala",
    "Tessera",
    "Akkad",
    "Hydron",
    "Seimeni",
}

TIER_S = {
    "Cinxia",
    "Casta",
    "Oestrus",
}

TIER_SS = {
    "Callisto",
    "Alator",
}

TIER_B = {
    "Spear",
    "Cerberus",
    "Coba",
    "Lith",
    "Lares",
    "Gaia",
    "Sinai",
}

TIER_EX = {
    "Terrorem",
}

# =========================================================
# ミッション除外
# =========================================================

EXCLUDED_MISSIONS = {
    "Excavation",
    "Defection",
    "Void Cascade",
    "Void Flood",
}

# =========================================================
# 惑星名
# =========================================================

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
    "Kuva Fortress": "クバ要塞",
    "Zariman": "ザリマン",
    "Jupiter Gas City": "木星",
}

# =========================================================
# ミッション名翻訳
# =========================================================

MISSION_TRANSLATIONS = {
    "Defense": "防衛",
    "Interception": "傍受",
    "Survival": "耐久",
    "Disruption": "分裂",
    "Mirror Defense": "ミラー防衛",
    "Void Armageddon": "アルマゲドン",
    "Infested Salvage": "感染回収",
    "Alchemy": "錬金術",
    "Mobile Defense": "機動防衛",
    "Extermination": "掃滅",
    "Capture": "確保",
    "Rescue": "救出",
    "Spy": "潜入",
    "Sabotage": "妨害",
    "Assassination": "抹殺",
    "Hijack": "ハイジャック",
    "Volatile": "変動",
    "Void Cascade": "カスケード",
    "Void Flood": "フラッド",
    "Excavation": "発掘",
    "Defection": "脱出",
}

# =========================================================
# HTTP
# =========================================================

SESSION = requests.Session()

SESSION.headers.update({
    "User-Agent": "Warframe-Arbitration-Discord-Bot/1.0"
})


def get_url(url):
    response = SESSION.get(
        url,
        timeout=REQUEST_TIMEOUT
    )
    response.raise_for_status()
    return response


# =========================================================
# Discord API
# =========================================================

def discord_request(method, endpoint, **kwargs):

    if not BOT_TOKEN:
        raise RuntimeError(
            "DISCORD_BOT_TOKEN が設定されていません"
        )

    url = DISCORD_API + endpoint

    headers = kwargs.pop("headers", {})
    headers["Authorization"] = f"Bot {BOT_TOKEN}"

    for attempt in range(5):

        response = SESSION.request(
            method,
            url,
            headers=headers,
            timeout=REQUEST_TIMEOUT,
            **kwargs
        )

        if response.status_code == 429:

            try:
                retry_after = response.json().get(
                    "retry_after", 2
                )
            except Exception:
                retry_after = 2

            print(
                f"Discord制限: {retry_after}秒待機"
            )

            time.sleep(float(retry_after) + 1)
            continue

        if response.status_code >= 500:

            time.sleep(2 + attempt)
            continue

        if response.status_code == 204:
            return None

        if not response.ok:

            print(
                f"Discord APIエラー: "
                f"{response.status_code} "
                f"{response.text[:500]}"
            )

            response.raise_for_status()

        if response.text:
            return response.json()

        return None

    raise RuntimeError(
        f"Discord APIの再試行上限: {endpoint}"
    )


# =========================================================
# ノードデータ取得
# =========================================================

def get_node_data():

    print("ノード情報を取得しています...")

    response = get_url(NODE_DATA_URL)

    data = response.json()

    nodes = {}

    for node_id, info in data.items():

        if not isinstance(info, dict):
            continue

        value = info.get("value", "")
        mission_type = info.get("type", "")

        if not value:
            continue

        match = re.match(
            r"^(.*?)\s*\((.*?)\)$",
            value
        )

        if match:

            node_name = match.group(1).strip()
            planet = match.group(2).strip()

        else:

            node_name = value.strip()
            planet = ""

        nodes[node_id] = {
            "node_id": node_id,
            "name": node_name,
            "planet": planet,
            "mission": mission_type,
            "enemy": info.get("enemy", ""),
        }

    print(f"取得したノード数: {len(nodes)}")

    return nodes


# =========================================================
# ティア判定
# =========================================================

def normalize_name(name):

    return (
        str(name)
        .strip()
        .casefold()
        .replace("-", "")
        .replace(" ", "")
    )


def get_tier(node_name, mission):

    name = normalize_name(node_name)

    # ミラー防衛はSS固定
    if normalize_name(mission) == normalize_name(
        "Mirror Defense"
    ):
        return "SS"

    if name in {
        normalize_name(x) for x in TIER_A
    }:
        return "A"

    if name in {
        normalize_name(x) for x in TIER_S
    }:
        return "S"

    if name in {
        normalize_name(x) for x in TIER_SS
    }:
        return "SS"

    if name in {
        normalize_name(x) for x in TIER_B
    }:
        return "B"

    if name in {
        normalize_name(x) for x in TIER_EX
    }:
        return "EX"

    # アルマゲドンはEX固定
    if normalize_name(mission) == normalize_name(
        "Void Armageddon"
    ):
        return "EX"

    # TerroremもEX固定
    if name == normalize_name("Terrorem"):
        return "EX"

    return None


# =========================================================
# 表示設定
# =========================================================

def format_tier(tier):

    if tier == "A":
        return f"{BLUE}🔵 A{RESET}"

    if tier == "S":
        return f"{RED}🔴 S{RESET}"

    if tier == "SS":
        return f"{RED}💓 SS{RESET}"

    if tier == "B":
        return "B"

    if tier == "EX":
        return "EX"

    return ""


def translate_planet(planet):

    return PLANET_TRANSLATIONS.get(
        planet,
        planet
    )


def translate_mission(mission):

    return MISSION_TRANSLATIONS.get(
        mission,
        mission
    )


# =========================================================
# 仲裁スケジュール取得
# =========================================================

def get_arbitration_schedule(nodes):

    print("仲裁スケジュールを取得しています...")

    response = get_url(ARBITRATION_URL)

    now = datetime.now(JST)

    start_time = now.replace(
        minute=0,
        second=0,
        microsecond=0
    )

    end_time = start_time + timedelta(
        days=DAYS_TO_SHOW
    )

    print(f"取得開始: {start_time}")
    print(f"取得終了: {end_time}")

    schedule = defaultdict(list)

    lines = response.text.splitlines()

    total_count = 0
    excluded_count = 0
    unknown_count = 0

    for line in lines:

        line = line.strip()

        if not line:
            continue

        parts = line.split(",")

        if len(parts) != 2:
            continue

        try:
            timestamp = int(parts[0])
        except ValueError:
            continue

        node_id = parts[1].strip()

        mission_time = datetime.fromtimestamp(
            timestamp,
            JST
        )

        if mission_time < start_time:
            continue

        if mission_time >= end_time:
            continue

        node = nodes.get(node_id)

        if not node:
            unknown_count += 1
            continue

        node_name = node["name"]
        planet = node["planet"]
        mission = node["mission"]

        if mission in EXCLUDED_MISSIONS:

            excluded_count += 1
            continue

        tier = get_tier(
            node_name,
            mission
        )

        # 指定されたティア以外は表示しない
        if tier not in {
            "A",
            "S",
            "SS",
            "B",
            "EX",
        }:

            unknown_count += 1
            continue

        date_key = mission_time.strftime(
            "%Y-%m-%d"
        )

        item = {
            "timestamp": timestamp,
            "time": mission_time.strftime("%H:%M"),
            "date": date_key,
            "node_id": node_id,
            "node": node_name,
            "planet": planet,
            "mission": mission,
            "tier": tier,
            "enemy": node["enemy"],
        }

        schedule[date_key].append(item)

        total_count += 1

    for date_key in schedule:

        schedule[date_key].sort(
            key=lambda x: x["timestamp"]
        )

    print(f"表示対象データ数: {total_count}")
    print(f"除外ミッション数: {excluded_count}")
    print(f"ティア対象外・ノード不明: {unknown_count}")

    return dict(schedule)


# =========================================================
# JSON保存
# =========================================================

def save_json(schedule):

    os.makedirs(
        OUTPUT_DIR,
        exist_ok=True
    )

    output = {
        "updated_at": datetime.now(
            JST
        ).isoformat(),
        "days": DAYS_TO_SHOW,
        "schedule": schedule,
    }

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

    print("サイト用JSON保存成功")


# =========================================================
# Discord表示
# =========================================================

def make_discord_line(item):

    time_text = item["time"]

    mission = translate_mission(
        item["mission"]
    )

    planet = translate_planet(
        item["planet"]
    )

    node = item["node"]

    tier = item["tier"]

    tier_text = format_tier(tier)

    return (
        f"{time_text}  "
        f"{mission}  "
        f"{node}  "
        f"{planet}  "
        f"[{tier_text}]"
    )


def make_day_message(date_key, items):

    date = datetime.strptime(
        date_key,
        "%Y-%m-%d"
    )

    weekday = [
        "月",
        "火",
        "水",
        "木",
        "金",
        "土",
        "日",
    ][date.weekday()]

    title = (
        f"【{date.month}/{date.day} "
        f"({weekday})】"
    )

    lines = [
        make_discord_line(item)
        for item in items
    ]

    content = (
        "```ansi\n"
        + title
        + "\n\n"
        + "\n\n".join(lines)
        + "\n```"
    )

    # Discordメッセージ上限対策
    if len(content) > 1950:

        chunks = []
        current = []

        for line in lines:

            test = (
                "```ansi\n"
                + title
                + "\n\n"
                + "\n\n".join(current + [line])
                + "\n```"
            )

            if len(test) > 1950 and current:

                chunks.append(
                    "```ansi\n"
                    + title
                    + "\n\n"
                    + "\n\n".join(current)
                    + "\n```"
                )

                current = [line]

            else:
                current.append(line)

        if current:

            chunks.append(
                "```ansi\n"
                + title
                + "\n\n"
                + "\n\n".join(current)
                + "\n```"
            )

        return chunks

    return [content]


# =========================================================
# Discordスレッド取得
# =========================================================

def get_active_threads(channel_id):

    try:

        data = discord_request(
            "GET",
            f"/channels/{channel_id}/threads/active"
        )

        return data.get("threads", [])

    except Exception as error:

        print(
            f"アクティブスレッド取得失敗: {error}"
        )

        return []


def get_archived_threads(channel_id):

    result = []

    endpoints = [
        f"/channels/{channel_id}/threads/archived/public",
        f"/channels/{channel_id}/threads/archived/private",
    ]

    for endpoint in endpoints:

        try:

            data = discord_request(
                "GET",
                endpoint,
                params={
                    "limit": 100
                }
            )

            result.extend(
                data.get("threads", [])
            )

        except Exception as error:

            print(
                f"アーカイブ取得失敗: {error}"
            )

    return result


def find_existing_threads(channel_id):

    threads = []

    threads.extend(
        get_active_threads(channel_id)
    )

    threads.extend(
        get_archived_threads(channel_id)
    )

    unique = {}

    for thread in threads:

        if thread.get("name") == THREAD_NAME:

            unique[thread["id"]] = thread

    return list(
        unique.values()
    )


# =========================================================
# スレッドメッセージ整理
# =========================================================

def clear_thread_messages(thread_id):

    print(
        f"スレッド内の古い投稿を確認: {thread_id}"
    )

    try:

        messages = discord_request(
            "GET",
            f"/channels/{thread_id}/messages",
            params={
                "limit": 100
            }
        )

    except Exception as error:

        print(
            f"メッセージ取得失敗: {error}"
        )

        return

    for message in messages:

        # Bot自身の投稿だけを削除
        if not message.get("author", {}).get(
            "bot", False
        ):
            continue

        message_id = message["id"]

        try:

            discord_request(
                "DELETE",
                f"/channels/{thread_id}/messages/{message_id}"
            )

            print(
                f"古い投稿削除: {message_id}"
            )

            time.sleep(0.3)

        except Exception as error:

            print(
                f"投稿削除失敗: {message_id} "
                f"{error}"
            )


# =========================================================
# 古いスレッド削除
# =========================================================

def delete_old_threads(
    channel_id,
    threads,
    keep_thread_id=None
):

    for thread in threads:

        thread_id = thread["id"]

        if thread_id == keep_thread_id:
            continue

        print(
            f"古いスレッド削除: {thread_id}"
        )

        try:

            discord_request(
                "DELETE",
                f"/channels/{thread_id}"
            )

            print(
                f"削除成功: {thread_id}"
            )

        except Exception as error:

            # 403でも全体を止めない
            print(
                f"削除できませんでした: "
                f"{thread_id} / {error}"
            )

            continue


# =========================================================
# 新しいスレッド作成
# =========================================================

def create_thread(channel_id):

    parent = discord_request(
        "POST",
        f"/channels/{channel_id}/messages",
        json={
            "content": (
                "Warframe 仲裁スケジュールを更新しました。"
            )
        }
    )

    message_id = parent["id"]

    thread = discord_request(
        "POST",
        f"/channels/{channel_id}/messages/"
        f"{message_id}/threads",
        json={
            "name": THREAD_NAME,
            "auto_archive_duration": 10080,
        }
    )

    print(
        f"スレッド作成成功: {thread['id']}"
    )

    return thread["id"]


# =========================================================
# スレッド再利用・投稿
# =========================================================

def send_schedule_to_thread(
    channel_id,
    thread_id,
    schedule
):

    # アーカイブ済みの場合は再開
    try:

        discord_request(
            "POST",
            f"/channels/{thread_id}",
            json={
                "archived": False
            }
        )

    except Exception as error:

        print(
            f"スレッド再開失敗: {error}"
        )

    # 過去のBot投稿を整理
    clear_thread_messages(thread_id)

    for date_key in sorted(schedule):

        items = schedule[date_key]

        messages = make_day_message(
            date_key,
            items
        )

        for content in messages:

            discord_request(
                "POST",
                f"/channels/{thread_id}/messages",
                json={
                    "content": content
                }
            )

            time.sleep(0.4)

        print(
            f"投稿完了: {date_key}"
        )


# =========================================================
# サーバーごとの投稿
# =========================================================

def send_discord_to_channel(
    channel_id,
    schedule
):

    print(
        f"Discord投稿開始: {channel_id}"
    )

    old_threads = find_existing_threads(
        channel_id
    )

    print(
        f"既存スレッド数: {len(old_threads)}"
    )

    # 既存スレッドを再利用
    thread_id = None

    if old_threads:

        old_threads.sort(
            key=lambda x: int(x["id"]),
            reverse=True
        )

        thread_id = old_threads[0]["id"]

        print(
            f"既存スレッドを再利用: {thread_id}"
        )

    else:

        thread_id = create_thread(
            channel_id
        )

    # 最新スケジュールを投稿
    send_schedule_to_thread(
        channel_id,
        thread_id,
        schedule
    )

    # 使用中以外の古いスレッドを削除
    delete_old_threads(
        channel_id,
        old_threads,
        keep_thread_id=thread_id
    )

    print(
        f"新しいスケジュール投稿完了: {channel_id}"
    )


def send_discord(schedule):

    print("Discord投稿開始")

    if not CHANNEL_IDS:

        print(
            "投稿先チャンネルIDがありません"
        )

        return

    failures = []

    for index, channel_id in enumerate(
        CHANNEL_IDS,
        start=1
    ):

        print(
            f"投稿先 {index}/{len(CHANNEL_IDS)}"
        )

        try:

            send_discord_to_channel(
                channel_id,
                schedule
            )

        except Exception as error:

            print(
                f"投稿先 {index} でエラー: {error}"
            )

            failures.append(
                (channel_id, str(error))
            )

            # 次のサーバーへ続行
            continue

    if failures:

        print("Discord投稿失敗一覧")

        for channel_id, error in failures:

            print(
                f"{channel_id}: {error}"
            )

    else:

        print(
            "すべてのDiscord投稿完了"
        )


# =========================================================
# メイン処理
# =========================================================

def main():

    print(
        "=================================="
    )

    print(
        "Warframe 仲裁スケジュール取得開始"
    )

    print(
        "=================================="
    )

    try:

        nodes = get_node_data()

        schedule = get_arbitration_schedule(
            nodes
        )

        if not schedule:

            print(
                "表示対象のスケジュールがありません"
            )

            return

        save_json(schedule)

        send_discord(schedule)

        print(
            "=================================="
        )

        print(
            "すべての処理が終了しました"
        )

        print(
            "=================================="
        )

    except Exception as error:

        print(
            f"処理エラー: {error}"
        )

        raise


if __name__ == "__main__":
    main()
