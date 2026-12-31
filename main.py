
import os
import re
import json
import time
import requests

from pathlib import Path
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo


# ============================================================
# 基本設定
# ============================================================

JST = ZoneInfo("Asia/Tokyo")

ARBITRATION_URL = "https://browse.wf/arbys.txt"

NODE_DATA_URL = (
    "https://raw.githubusercontent.com/"
    "WFCD/warframe-worldstate-data/master/data/solNodes.json"
)

TIER_URL = "https://browse.wf/supplemental-data/arbyTiers.js"

DISCORD_API = "https://discord.com/api/v10"

DISCORD_BOT_TOKEN = os.getenv("DISCORD_BOT_TOKEN")

# 投稿先チャンネル
CHANNEL_IDS = [
    os.getenv("DISCORD_CHANNEL_ID"),
    os.getenv("DISCORD_CHANNEL_ID_2"),
]

CHANNEL_IDS = list(dict.fromkeys(
    channel_id.strip()
    for channel_id in CHANNEL_IDS
    if channel_id and channel_id.strip()
))

SCHEDULE_DAYS = 14

OUTPUT_FILE = Path("site/schedule.json")

THREAD_NAME = "Warframe 仲裁スケジュール"

PARENT_MESSAGE_CONTENT = (
    "## Warframe 仲裁スケジュール\n"
    "14日分の予定｜日本時間"
)

REQUEST_TIMEOUT = 30


# ============================================================
# ティア設定
# ============================================================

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

DISPLAY_TIERS = {
    "A",
    "S",
    "SS",
    "B",
    "EX",
}


# ============================================================
# 除外ミッション
# ============================================================

EXCLUDED_MISSIONS = {
    "excavation",
    "defection",
    "voidcascade",
    "voidflood",
}


# ============================================================
# Discord ANSIカラー
# ============================================================

ANSI_BLUE = "\u001b[34m"
ANSI_RED = "\u001b[31m"
ANSI_RESET = "\u001b[0m"


# ============================================================
# 翻訳
# ============================================================

MISSION_TRANSLATIONS = {
    "Interception": "傍受",
    "Defection": "脱出",
    "Defense": "防衛",
    "Survival": "耐久",
    "Disruption": "分裂",
    "Void Armageddon": "アルマゲドン",
    "Armageddon": "アルマゲドン",
    "Mirror Defense": "ミラー防衛",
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


# ============================================================
# 共通処理
# ============================================================

def log(message):
    now = datetime.now(JST).strftime("%Y-%m-%d %H:%M:%S")
    print(f"[{now}] {message}")


def normalize_name(value):
    value = str(value or "").strip().casefold()
    return re.sub(r"[\s_\-]", "", value)


def get_response(url):
    response = requests.get(
        url,
        timeout=REQUEST_TIMEOUT,
        headers={
            "User-Agent": "Warframe-Arbitration-Bot"
        }
    )
    response.raise_for_status()
    return response


# ============================================================
# ノード情報
# ============================================================

def get_node_data():
    log("ノード情報を取得しています...")

    data = get_response(NODE_DATA_URL).json()

    if not isinstance(data, dict):
        raise RuntimeError("ノード情報の形式が正しくありません。")

    log(f"取得したノード情報: {len(data)}")

    return data


def get_node_location(node):
    value = str(node.get("value", "")).strip()

    # 形式: Planet / Node
    if "/" in value:
        parts = [
            part.strip()
            for part in value.split("/")
        ]

        if len(parts) >= 2:
            return parts[-1], parts[0]

    # 形式: Node (Planet)
    match = re.match(
        r"^(.+?)\s*\((.+?)\)$",
        value
    )

    if match:
        return (
            match.group(1).strip(),
            match.group(2).strip()
        )

    return value, ""


# ============================================================
# 補助ティア情報
# ============================================================

def normalize_tier(value):
    if not value:
        return "F"

    match = re.search(
        r"\b(EX|SS|S|A\+|A-|A|B\+|B-|B|C|D|F)\b",
        str(value).upper()
    )

    return match.group(1) if match else "F"


def get_tier_data():
    log("補助ティア情報を取得しています...")

    try:
        text = get_response(TIER_URL).text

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
            ["'](EX|SS|[SABCDF][+-]?)["']""",
            re.VERBOSE | re.IGNORECASE
        )

        for match in pattern.finditer(text):
            key = match.group(1).strip()
            tiers[normalize_name(key)] = normalize_tier(
                match.group(2)
            )

        log(f"取得した補助ティア数: {len(tiers)}")

        return tiers

    except Exception as error:
        log(f"補助ティア取得エラー: {error}")
        log("手動設定ティアのみ使用します。")
        return {}


# ============================================================
# 仲裁スケジュール取得
# ============================================================

def get_arbitration_data():
    log("仲裁スケジュールを取得しています...")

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

    log(f"取得したスケジュール数: {len(entries)}")

    return entries


# ============================================================
# ミッション翻訳
# ============================================================

def translate_mission(mission_type):
    mission_type = str(mission_type or "").strip()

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


# ============================================================
# ティア判定
# ============================================================

def get_node_tier(node_id, node_name, tiers, mission_type):

    node_key = normalize_name(node_name)
    mission_key = normalize_name(mission_type)

    # ミラー防衛はSS
    if (
        "mirrordefense" in mission_key
        or "mirrordefense" in node_key
    ):
        return "SS"

    # アルマゲドンはEX
    if "armageddon" in mission_key:
        return "EX"

    # TerroremはEX
    if node_key == "terrorem":
        return "EX"

    # 手動設定を優先
    for name in TIER_A:
        if normalize_name(name) == node_key:
            return "A"

    for name in TIER_S:
        if normalize_name(name) == node_key:
            return "S"

    for name in TIER_SS:
        if normalize_name(name) == node_key:
            return "SS"

    for name in TIER_B:
        if normalize_name(name) == node_key:
            return "B"

    for name in TIER_EX:
        if normalize_name(name) == node_key:
            return "EX"

    # 補助ティア
    tier = tiers.get(normalize_name(node_id))

    if not tier:
        tier = tiers.get(node_key)

    if tier in DISPLAY_TIERS:
        return tier

    return None


# ============================================================
# スケジュール作成
# ============================================================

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

    log(f"取得開始: {start}")
    log(f"取得終了: {end}")

    raw_entries = get_arbitration_data()

    schedule = []

    excluded_count = 0
    unknown_count = 0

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
            log(f"ノード情報なし: {node_id}")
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

        mission_key = normalize_name(mission_type)

        if mission_key in EXCLUDED_MISSIONS:
            excluded_count += 1
            continue

        tier = get_node_tier(
            node_id,
            node_name,
            tiers,
            mission_type
        )

        if tier not in DISPLAY_TIERS:
            unknown_count += 1
            continue

        mission_jp = translate_mission(mission_type)

        faction_jp = FACTION_TRANSLATIONS.get(
            faction,
            faction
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
            "mission_type": mission_jp,
            "faction": faction_jp,
        })

    schedule.sort(
        key=lambda item: item["timestamp"]
    )

    log(f"表示対象: {len(schedule)}")
    log(f"除外ミッション: {excluded_count}")
    log(f"ティア未登録・対象外: {unknown_count}")

    if not schedule:
        raise RuntimeError(
            "スケジュールが取得できませんでした。"
        )

    return schedule


# ============================================================
# Discord表示
# ============================================================

def get_tier_display(tier):

    if tier == "A":
        return f"{ANSI_BLUE}🔵 A{ANSI_RESET}"

    if tier == "S":
        return f"{ANSI_RED}🔴 S{ANSI_RESET}"

    if tier == "SS":
        return f"{ANSI_RED}💓 SS{ANSI_RESET}"

    return tier


def make_discord_line(item):

    tier_text = get_tier_display(item["tier"])

    first_line = (
        f"{item['time']}  "
        f"{item['mission_type']}  "
        f"{tier_text}"
    )

    location = item["node"]

    if item["planet"]:
        location += f"  {item['planet']}"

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


# ============================================================
# サイト用JSON
# ============================================================

def save_schedule_json(schedule):

    log("サイト用JSONを保存しています...")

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

    log(f"JSON保存完了: {OUTPUT_FILE}")


# ============================================================
# Discord API
# ============================================================

def discord_request(method, endpoint, **kwargs):

    if not DISCORD_BOT_TOKEN:
        raise RuntimeError(
            "DISCORD_BOT_TOKEN が設定されていません。"
        )

    url = f"{DISCORD_API}{endpoint}"

    headers = {
        "Authorization": f"Bot {DISCORD_BOT_TOKEN}",
        "Content-Type": "application/json",
    }

    for attempt in range(8):

        try:
            response = requests.request(
                method,
                url,
                headers=headers,
                timeout=REQUEST_TIMEOUT,
                **kwargs
            )

        except requests.RequestException as error:
            if attempt == 7:
                raise RuntimeError(
                    f"Discord通信エラー: {method} {url} / {error}"
                )

            time.sleep(2 + attempt)
            continue

        if response.status_code == 429:

            try:
                wait_time = float(
                    response.json().get("retry_after", 5)
                )
            except Exception:
                wait_time = 5

            log(f"Discordレート制限。{wait_time}秒待機")

            time.sleep(wait_time + 1)
            continue

        if response.status_code >= 500:

            if attempt == 7:
                raise RuntimeError(
                    f"Discordサーバーエラー: "
                    f"{method} {url} / "
                    f"{response.status_code} {response.text}"
                )

            time.sleep(3 + attempt)
            continue

        if not response.ok:
            raise RuntimeError(
                f"Discord APIエラー: "
                f"{method} {url} / "
                f"{response.status_code} {response.text}"
            )

        if response.text:
            return response.json()

        return {}

    raise RuntimeError(
        f"Discord API再試行回数超過: {method} {url}"
    )


# ============================================================
# Discord チャンネル情報
# ============================================================

def get_channel_info(channel_id):

    log(f"親チャンネル情報を取得: {channel_id}")

    channel = discord_request(
        "GET",
        f"/channels/{channel_id}"
    )

    if not channel.get("guild_id"):
        raise RuntimeError(
            f"サーバーIDを取得できません。"
            f"チャンネルIDが親チャンネルか確認してください: {channel_id}"
        )

    return channel


# ============================================================
# スレッド一覧取得
# ============================================================

def get_active_threads(guild_id):

    log(f"アクティブスレッド取得: guild={guild_id}")

    result = discord_request(
        "GET",
        f"/guilds/{guild_id}/threads/active"
    )

    return result.get("threads", [])


def get_archived_threads(channel_id, private=False):

    thread_type = "private" if private else "public"

    log(
        f"アーカイブ済み{thread_type}スレッド取得: "
        f"channel={channel_id}"
    )

    endpoint = (
        f"/channels/{channel_id}/threads/archived/"
        f"{thread_type}"
    )

    all_threads = []
    before = None

    while True:

        params = {
            "limit": 100
        }

        if private:
            params["joined"] = "true"

        if before:
            params["before"] = before

        result = discord_request(
            "GET",
            endpoint,
            params=params
        )

        threads = result.get("threads", [])

        all_threads.extend(threads)

        if not result.get("has_more"):
            break

        if not threads:
            break

        oldest = threads[-1]

        archive_timestamp = (
            oldest.get("thread_metadata", {})
            .get("archive_timestamp")
        )

        if not archive_timestamp:
            raise RuntimeError(
                f"{thread_type}スレッドのページ送りに必要な"
                "archive_timestampがありません。"
            )

        if archive_timestamp == before:
            raise RuntimeError(
                f"{thread_type}スレッド一覧のページ送りが停止しました。"
            )

        before = archive_timestamp

    return all_threads


def get_all_channel_threads(channel_id, guild_id):

    threads = {}

    # アクティブスレッド
    active = get_active_threads(guild_id)

    for thread in active:
        if thread.get("parent_id") == channel_id:
            threads[thread["id"]] = thread

    # アーカイブ済み公開スレッド
    public_threads = get_archived_threads(
        channel_id,
        private=False
    )

    for thread in public_threads:
        threads[thread["id"]] = thread

    # アーカイブ済み非公開スレッド
    private_threads = get_archived_threads(
        channel_id,
        private=True
    )

    for thread in private_threads:
        threads[thread["id"]] = thread

    return list(threads.values())


# ============================================================
# 削除対象スレッド判定
# ============================================================

def find_old_arbitration_threads(threads, channel_id):

    targets = []

    for thread in threads:

        if thread.get("parent_id") != channel_id:
            continue

        if thread.get("name") != THREAD_NAME:
            continue

        targets.append(thread)

    return targets


# ============================================================
# 旧スレッド削除
# ============================================================

def delete_old_arbitration_threads(channel_id, guild_id):

    log(f"チャンネル {channel_id}: 旧スレッド削除開始")

    # 一覧を完全に取得できなければ削除・新規作成に進まない
    threads = get_all_channel_threads(
        channel_id,
        guild_id
    )

    targets = find_old_arbitration_threads(
        threads,
        channel_id
    )

    log(
        f"チャンネル {channel_id}: "
        f"削除対象 {len(targets)} 件"
    )

    deletion_errors = []

    for thread in targets:

        thread_id = thread["id"]

        log(
            f"旧スレッド削除: "
            f"{thread.get('name')} / {thread_id}"
        )

        try:

            discord_request(
                "DELETE",
                f"/channels/{thread_id}"
            )

            log(f"スレッド削除成功: {thread_id}")

        except Exception as error:

            log(
                f"スレッド削除失敗: "
                f"{thread_id} / {error}"
            )

            deletion_errors.append(str(error))

        # スレッドの親投稿も削除を試みる
        # 削除権限がない場合でも、スレッド削除確認は続ける
        try:

            discord_request(
                "DELETE",
                f"/channels/{channel_id}/messages/{thread_id}"
            )

        except Exception as error:

            log(
                f"親投稿削除は未完了または不要: "
                f"{thread_id} / {error}"
            )

    # 削除後に一覧を再取得して確認
    log(f"チャンネル {channel_id}: 削除確認中")

    remaining_threads = get_all_channel_threads(
        channel_id,
        guild_id
    )

    remaining = find_old_arbitration_threads(
        remaining_threads,
        channel_id
    )

    if remaining:

        remaining_ids = [
            thread.get("id")
            for thread in remaining
        ]

        raise RuntimeError(
            "旧スレッドが残っています。"
            f"新規スレッドは作成しません。残存ID: {remaining_ids}"
        )

    log(
        f"チャンネル {channel_id}: "
        "旧スレッド削除確認完了"
    )

    if deletion_errors:
        log(
            "削除時にエラーがありましたが、"
            "再取得では対象スレッドが残っていません。"
        )


# ============================================================
# Discord投稿用データ整理
# ============================================================

def group_schedule_by_date(schedule):

    grouped = {}

    for item in schedule:

        grouped.setdefault(
            item["date"],
            []
        ).append(item)

    return grouped


# ============================================================
# Discordスレッド作成
# ============================================================

def create_arbitration_thread(channel_id):

    log(f"新しいスレッド作成: {channel_id}")

    parent = discord_request(
        "POST",
        f"/channels/{channel_id}/messages",
        json={
            "content": PARENT_MESSAGE_CONTENT
        }
    )

    parent_id = parent["id"]

    try:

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

    except Exception:

        # スレッド作成に失敗した場合、親投稿だけ残さない
        try:
            discord_request(
                "DELETE",
                f"/channels/{channel_id}/messages/{parent_id}"
            )
        except Exception:
            pass

        raise

    thread_id = thread["id"]

    log(f"新しいスレッド作成完了: {thread_id}")

    return thread_id


# ============================================================
# Discordスケジュール投稿
# ============================================================

def post_schedule_to_thread(thread_id, schedule):

    grouped = group_schedule_by_date(schedule)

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

        log(f"Discord投稿完了: {date}")


# ============================================================
# チャンネル単位の処理
# ============================================================

def process_channel(channel_id, schedule):

    log("=" * 50)
    log(f"チャンネル処理開始: {channel_id}")

    # 親チャンネルの存在確認とguild_id取得
    channel = get_channel_info(channel_id)

    guild_id = channel["guild_id"]

    log(f"サーバーID確認: {guild_id}")

    # 旧スレッドを削除し、残っていないことを確認
    delete_old_arbitration_threads(
        channel_id,
        guild_id
    )

    # 削除確認後にのみ新しいスレッドを作成
    thread_id = create_arbitration_thread(
        channel_id
    )

    # 14日分を投稿
    post_schedule_to_thread(
        thread_id,
        schedule
    )

    log(f"チャンネル処理完了: {channel_id}")


# ============================================================
# 全チャンネル投稿
# ============================================================

def send_schedule_to_all_channels(schedule):

    log("=" * 60)
    log("Discord投稿処理開始")

    if not DISCORD_BOT_TOKEN:
        raise RuntimeError(
            "DISCORD_BOT_TOKEN が設定されていません。"
        )

    if not CHANNEL_IDS:
        raise RuntimeError(
            "DISCORD_CHANNEL_ID または "
            "DISCORD_CHANNEL_ID_2 が設定されていません。"
        )

    errors = []

    for channel_id in CHANNEL_IDS:

        try:

            process_channel(
                channel_id,
                schedule
            )

        except Exception as error:

            log(
                f"チャンネル処理失敗: "
                f"{channel_id} / {error}"
            )

            errors.append(
                f"{channel_id}: {error}"
            )

            # 次のチャンネルの処理は継続する
            continue

    log("=" * 60)

    if errors:

        raise RuntimeError(
            "一部チャンネルで処理に失敗しました。\n"
            + "\n".join(errors)
        )

    log("全チャンネルへの投稿が完了しました。")


# ============================================================
# メイン
# ============================================================

def main():

    log("=" * 60)
    log("Warframe 仲裁スケジュール取得開始")

    # ノード情報
    nodes = get_node_data()

    # 補助ティア情報
    tiers = get_tier_data()

    # スケジュール取得・整形
    schedule = get_schedule_data(
        nodes,
        tiers
    )

    # サイト用JSON保存
    save_schedule_json(schedule)

    log("=" * 50)

    # Discord投稿
    send_schedule_to_all_channels(
        schedule
    )

    log("=" * 60)
    log("すべての処理が完了しました。")


if __name__ == "__main__":
    main()
