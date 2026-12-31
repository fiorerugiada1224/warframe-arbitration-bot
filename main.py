
import os
import re
import json
import time
import requests

from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from urllib.parse import quote

# ============================================================
# 設定
# ============================================================

JST = ZoneInfo("Asia/Tokyo")

ARBITRATION_URL = "https://browse.wf/arbys.txt"

NODE_DATA_URL = (
    "https://raw.githubusercontent.com/"
    "WFCD/warframe-worldstate-data/master/data/solNodes.json"
)

DISCORD_API = "https://discord.com/api/v10"

BOT_TOKEN = os.getenv("DISCORD_BOT_TOKEN")

CHANNEL_IDS = [
    os.getenv("DISCORD_CHANNEL_ID"),
    os.getenv("DISCORD_CHANNEL_ID_2"),
]

CHANNEL_IDS = [x for x in CHANNEL_IDS if x]

THREAD_NAME = "Warframe 仲裁スケジュール"

DAYS_TO_SHOW = 14
REQUEST_TIMEOUT = 30

OUTPUT_DIR = "site"
OUTPUT_FILE = os.path.join(OUTPUT_DIR, "schedule.json")

SESSION = requests.Session()


# ============================================================
# ティア設定
# ============================================================

TIER_A = {
    "helene",
    "odin",
    "ose",
    "hyf",
    "taranis",
    "kala",
    "tessera",
    "akkad",
    "hydron",
    "seimeni",
}

TIER_S = {
    "cinxia",
    "casta",
    "oestrus",
}

TIER_SS = {
    "callisto",
    "alator",
}

TIER_B = {
    "spear",
    "cerberus",
    "coba",
    "lith",
    "lares",
    "gaia",
    "sinai",
}

TIER_EX = {
    "terrorem",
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
# 共通処理
# ============================================================

def normalize_name(value):
    """
    英語名の大文字小文字、空白、記号の違いを吸収する。
    """
    value = str(value or "").strip().casefold()
    return re.sub(r"[\s\-_]", "", value)


def log(message):
    print(f"[{datetime.now(JST).strftime('%Y-%m-%d %H:%M:%S')}] {message}")


def get_json(url):
    response = SESSION.get(url, timeout=REQUEST_TIMEOUT)
    response.raise_for_status()
    return response.json()


def get_text(url):
    response = SESSION.get(url, timeout=REQUEST_TIMEOUT)
    response.raise_for_status()
    return response.text


# ============================================================
# ノード情報取得
# ============================================================

def parse_node_value(value):
    """
    solNodes.json の value から惑星名とノード名を取得する。

    例:
        Mercury / Lares
        Lares (Mercury)
    """

    value = str(value or "").strip()

    if "/" in value:
        parts = [x.strip() for x in value.split("/") if x.strip()]

        if len(parts) >= 2:
            return parts[0], parts[-1]

    match = re.match(r"^(.*?)\s*\((.*?)\)$", value)

    if match:
        return match.group(2).strip(), match.group(1).strip()

    return "", value


def get_node_data():
    log("ノード情報を取得しています...")

    raw_data = get_json(NODE_DATA_URL)

    if not isinstance(raw_data, dict):
        raise ValueError("ノード情報の形式が不正です。")

    nodes = {}

    for node_id, data in raw_data.items():

        if not isinstance(data, dict):
            continue

        value = data.get("value", "")

        planet, node_name = parse_node_value(value)

        mission_type = (
            data.get("type")
            or data.get("missionType")
            or ""
        )

        if not node_name:
            continue

        nodes[node_id] = {
            "node_id": node_id,
            "planet": planet,
            "node": node_name,
            "mission": str(mission_type),
        }

    log(f"取得したノード情報: {len(nodes)}")

    return nodes


# ============================================================
# ミッション名の整形
# ============================================================

def format_mission_name(mission):
    normalized = normalize_name(mission)

    names = {
        "mirrordefense": "Mirror Defense",
        "voidarmageddon": "Armageddon",
        "armageddon": "Armageddon",
        "voidcascade": "Void Cascade",
        "voidflood": "Void Flood",
        "excavation": "Excavation",
        "defection": "Defection",
        "survival": "Survival",
        "defense": "Defense",
        "mobiledefense": "Mobile Defense",
        "interception": "Interception",
        "disruption": "Disruption",
        "assassination": "Assassination",
        "capture": "Capture",
        "rescue": "Rescue",
        "sabotage": "Sabotage",
        "spy": "Spy",
        "extermination": "Extermination",
    }

    return names.get(normalized, str(mission or "Unknown"))


# ============================================================
# ティア判定
# ============================================================

def get_tier(node_name, mission):
    node_key = normalize_name(node_name)
    mission_key = normalize_name(mission)

    # ミラー防衛はSS
    if mission_key in {
        "mirrordefense",
        "voidmirrordefense",
    }:
        return "SS"

    # アルマゲドンはEX
    if "armageddon" in mission_key:
        return "EX"

    # Terrorem はEX
    if node_key in TIER_EX:
        return "EX"

    # ノード名による判定
    if node_key in TIER_SS:
        return "SS"

    if node_key in TIER_S:
        return "S"

    if node_key in TIER_A:
        return "A"

    if node_key in TIER_B:
        return "B"

    return None


def get_tier_display(tier):
    """
    Discord ANSIカラー表示。
    """

    if tier == "SS":
        return "\u001b[31m💓 SS\u001b[0m"

    if tier == "S":
        return "\u001b[31m🔴 S\u001b[0m"

    if tier == "A":
        return "\u001b[34m🔵 A\u001b[0m"

    if tier == "B":
        return "B"

    if tier == "EX":
        return "EX"

    return ""


# ============================================================
# 仲裁スケジュール取得
# ============================================================

def parse_arbitration_data(raw_text):
    """
    browse.wf/arbys.txt の形式:

        1727884800,SettlementNode11
        1727888400,ClanNode10
        1727892000,SolNode64

    Unix時刻とノードIDを取得する。
    """

    results = []

    for line in raw_text.splitlines():

        line = line.strip()

        if not line:
            continue

        parts = line.split(",")

        if len(parts) < 2:
            continue

        try:
            timestamp = int(parts[0].strip())
        except (ValueError, TypeError):
            continue

        node_id = parts[1].strip()

        if not node_id:
            continue

        results.append({
            "timestamp": timestamp,
            "node_id": node_id,
        })

    return results


def get_arbitration_schedule(nodes):
    log("仲裁スケジュールを取得しています...")

    raw_text = get_text(ARBITRATION_URL)

    raw_schedule = parse_arbitration_data(raw_text)

    log(f"取得したスケジュール数: {len(raw_schedule)}")

    now = datetime.now(JST)

    start_time = now.replace(
        minute=0,
        second=0,
        microsecond=0,
    )

    end_time = start_time + timedelta(days=DAYS_TO_SHOW)

    start_timestamp = int(start_time.timestamp())
    end_timestamp = int(end_time.timestamp())

    schedule = []

    excluded_count = 0
    unknown_count = 0

    for item in raw_schedule:

        timestamp = item["timestamp"]
        node_id = item["node_id"]

        if timestamp < start_timestamp:
            continue

        if timestamp >= end_timestamp:
            continue

        node_info = nodes.get(node_id)

        if not node_info:
            continue

        node_name = node_info["node"]
        planet = node_info["planet"]
        mission = node_info["mission"]

        mission_key = normalize_name(mission)
        mission_name = format_mission_name(mission)

        # 除外ミッション
        if mission_key in EXCLUDED_MISSIONS:
            excluded_count += 1
            continue

        # Dark Sector 系を除外
        if "darksector" in normalize_name(node_name):
            excluded_count += 1
            continue

        # ティア判定
        tier = get_tier(node_name, mission)

        # 指定されていないノードは表示しない
        if tier is None:
            unknown_count += 1
            continue

        # 日時
        dt = datetime.fromtimestamp(timestamp, JST)

        schedule.append({
            "timestamp": timestamp,
            "datetime": dt.isoformat(),
            "date": dt.strftime("%Y-%m-%d"),
            "date_display": dt.strftime("%m/%d"),
            "time": dt.strftime("%H:%M"),
            "node_id": node_id,
            "node": node_name,
            "planet": planet,
            "mission": mission_name,
            "tier": tier,
        })

    schedule.sort(key=lambda x: x["timestamp"])

    log(f"表示対象: {len(schedule)}")
    log(f"除外ミッション: {excluded_count}")
    log(f"ティア未登録・対象外: {unknown_count}")

    return schedule


# ============================================================
# JSON保存
# ============================================================

def save_schedule_json(schedule):
    os.makedirs(OUTPUT_DIR, exist_ok=True)

    output = {
        "updated_at": datetime.now(JST).isoformat(),
        "days": DAYS_TO_SHOW,
        "schedule": schedule,
    }

    with open(OUTPUT_FILE, "w", encoding="utf-8") as file:
        json.dump(
            output,
            file,
            ensure_ascii=False,
            indent=2,
        )

    log(f"JSON保存完了: {OUTPUT_FILE}")


# ============================================================
# Discord API
# ============================================================

def discord_request(
    method,
    endpoint,
    *,
    params=None,
    json_data=None,
):
    if not BOT_TOKEN:
        raise RuntimeError("DISCORD_BOT_TOKEN が設定されていません。")

    url = f"{DISCORD_API}{endpoint}"

    headers = {
        "Authorization": f"Bot {BOT_TOKEN}",
        "Content-Type": "application/json",
    }

    for attempt in range(6):

        response = SESSION.request(
            method,
            url,
            headers=headers,
            params=params,
            json=json_data,
            timeout=REQUEST_TIMEOUT,
        )

        if response.status_code == 429:

            try:
                retry_after = float(
                    response.json().get("retry_after", 2)
                )
            except Exception:
                retry_after = 2

            log(f"Discord制限中。{retry_after}秒待機します。")
            time.sleep(retry_after + 0.5)
            continue

        if response.status_code == 204:
            return None

        if response.status_code >= 500:
            if attempt < 5:
                time.sleep(2 + attempt)
                continue

        if not response.ok:
            raise RuntimeError(
                f"Discord API エラー: "
                f"{response.status_code} "
                f"{response.text[:1000]}"
            )

        if not response.text:
            return None

        return response.json()

    raise RuntimeError("Discord API の再試行回数を超えました。")


# ============================================================
# スレッド取得
# ============================================================

def get_active_threads(channel_id):
    endpoint = f"/channels/{channel_id}/threads/active"

    data = discord_request("GET", endpoint)

    if not isinstance(data, dict):
        raise RuntimeError("アクティブスレッドの取得結果が不正です。")

    return data.get("threads", [])


def get_archived_threads(channel_id, private=False):
    """
    アーカイブ済みスレッドをページングして全取得する。

    before にはスレッドIDではなく archive_timestamp を使用する。
    """

    thread_type = "private" if private else "public"

    endpoint = (
        f"/channels/{channel_id}/threads/archived/{thread_type}"
    )

    all_threads = []
    before = None
    seen_cursors = set()

    while True:

        params = {
            "limit": 100,
        }

        if private:
            params["joined"] = "true"

        if before:
            params["before"] = before

        data = discord_request(
            "GET",
            endpoint,
            params=params,
        )

        if not isinstance(data, dict):
            raise RuntimeError(
                f"{thread_type}アーカイブの取得結果が不正です。"
            )

        threads = data.get("threads", [])

        all_threads.extend(threads)

        if not data.get("has_more"):
            break

        if not threads:
            raise RuntimeError(
                f"{thread_type}アーカイブのページングに失敗しました。"
            )

        oldest = threads[-1]

        metadata = oldest.get("thread_metadata") or {}
        next_cursor = metadata.get("archive_timestamp")

        if not next_cursor:
            raise RuntimeError(
                f"{thread_type}アーカイブの次ページ日時を取得できません。"
            )

        if next_cursor in seen_cursors:
            raise RuntimeError(
                f"{thread_type}アーカイブのページングが停止しました。"
            )

        seen_cursors.add(next_cursor)
        before = next_cursor

    return all_threads


def get_all_channel_threads(channel_id):
    """
    アクティブ・公開アーカイブ・非公開アーカイブを取得する。

    一部でも取得に失敗した場合は例外にして、
    削除確認ができない状態で新スレッドを作らない。
    """

    log(f"チャンネル {channel_id}: スレッド一覧を取得")

    active = get_active_threads(channel_id)

    archived_public = get_archived_threads(
        channel_id,
        private=False,
    )

    archived_private = get_archived_threads(
        channel_id,
        private=True,
    )

    combined = {}

    for thread in active + archived_public + archived_private:

        thread_id = thread.get("id")

        if thread_id:
            combined[thread_id] = thread

    result = list(combined.values())

    log(
        f"取得スレッド数: "
        f"active={len(active)}, "
        f"public={len(archived_public)}, "
        f"private={len(archived_private)}"
    )

    return result


# ============================================================
# 旧スレッド削除
# ============================================================

def find_old_threads(threads):
    return [
        thread
        for thread in threads
        if thread.get("name") == THREAD_NAME
    ]


def delete_old_threads(channel_id):
    """
    旧スレッドを全削除して、再取得して残存確認する。

    1. 全スレッド取得
    2. 名前が一致する旧スレッドを削除
    3. 全スレッドを再取得
    4. 旧スレッドが残っていないことを確認
    5. 確認できた場合だけ新規作成を許可
    """

    log(f"チャンネル {channel_id}: 旧スレッド削除開始")

    # まず全スレッドを取得
    threads = get_all_channel_threads(channel_id)

    old_threads = find_old_threads(threads)

    if not old_threads:
        log("削除対象の旧スレッドはありません。")
    else:
        log(f"削除対象: {len(old_threads)}件")

    delete_errors = []

    for thread in old_threads:

        thread_id = thread["id"]
        thread_name = thread.get("name", "")

        try:
            log(
                f"削除中: {thread_name} "
                f"({thread_id})"
            )

            discord_request(
                "DELETE",
                f"/channels/{thread_id}",
            )

            log(f"削除リクエスト成功: {thread_id}")

        except Exception as error:

            delete_errors.append({
                "id": thread_id,
                "error": str(error),
            })

            log(
                f"削除失敗: {thread_id} / {error}"
            )

    # Discord側の反映を少し待つ
    time.sleep(2)

    # 必ず再取得して確認する
    log("旧スレッドの削除確認を行います。")

    verified_threads = get_all_channel_threads(channel_id)

    remaining = find_old_threads(verified_threads)

    if remaining:

        remaining_ids = [
            f"{x.get('name')} ({x.get('id')})"
            for x in remaining
        ]

        raise RuntimeError(
            "旧スレッドが残っているため、新規作成を中止します。 "
            + ", ".join(remaining_ids)
        )

    log("旧スレッドが残っていないことを確認しました。")

    if delete_errors:
        log(
            "削除時にエラーが発生したものの、"
            "再取得では旧スレッドが残っていませんでした。"
        )

    return True


# ============================================================
# 新しいスレッド作成
# ============================================================

def create_new_thread(channel_id):
    """
    親チャンネルに新しい公開スレッドを作成する。
    """

    log(f"新しいスレッドを作成: {channel_id}")

    data = discord_request(
        "POST",
        f"/channels/{channel_id}/threads",
        json_data={
            "name": THREAD_NAME,
            "type": 11,
            "auto_archive_duration": 10080,
        },
    )

    if not isinstance(data, dict) or not data.get("id"):
        raise RuntimeError("新しいスレッドを作成できませんでした。")

    thread_id = data["id"]

    log(f"新スレッド作成完了: {thread_id}")

    return thread_id


# ============================================================
# Discord表示用データ
# ============================================================

def make_schedule_line(item):
    """
    時間・ミッション・惑星・ノード・ティアの位置を揃える。
    """

    time_text = item["time"]
    mission = item["mission"]
    planet = item["planet"]
    node = item["node"]
    tier = item["tier"]

    tier_text = get_tier_display(tier)

    # ANSIコードブロック内で列を揃える
    return (
        f"{time_text:<5}  "
        f"{mission:<18}  "
        f"{planet:<12}  "
        f"{node:<14}  "
        f"{tier_text}"
    )


def make_day_message(date_text, items):
    """
    1日分の表示を作成する。
    """

    lines = []

    lines.append(f"📅 {date_text}")
    lines.append("")

    for item in items:
        lines.append(make_schedule_line(item))
        lines.append("")

    body = "\n".join(lines).rstrip()

    return f"```ansi\n{body}\n```"


def make_discord_messages(schedule):
    """
    日付ごとに分けてDiscord用メッセージを作る。
    """

    grouped = {}

    for item in schedule:
        grouped.setdefault(item["date"], []).append(item)

    messages = []

    for date_text in sorted(grouped):

        items = grouped[date_text]

        message = make_day_message(
            date_text,
            items,
        )

        # Discordの2000文字制限対策
        if len(message) <= 1900:
            messages.append(message)
            continue

        # 1日分が長すぎる場合は分割
        current_lines = [
            f"📅 {date_text}",
            "",
        ]

        for item in items:

            line = make_schedule_line(item)

            candidate = "\n".join(
                current_lines + [line, ""]
            )

            candidate_message = (
                f"```ansi\n{candidate.rstrip()}\n```"
            )

            if len(candidate_message) > 1900:

                if len(current_lines) > 2:
                    messages.append(
                        "```ansi\n"
                        + "\n".join(current_lines).rstrip()
                        + "\n```"
                    )

                current_lines = [
                    f"📅 {date_text}（続き）",
                    "",
                    line,
                    "",
                ]

            else:
                current_lines.append(line)
                current_lines.append("")

        if len(current_lines) > 2:
            messages.append(
                "```ansi\n"
                + "\n".join(current_lines).rstrip()
                + "\n```"
            )

    return messages


# ============================================================
# Discordへスケジュール送信
# ============================================================

def send_message_to_thread(thread_id, content):
    discord_request(
        "POST",
        f"/channels/{thread_id}/messages",
        json_data={
            "content": content,
        },
    )


def send_schedule_to_thread(thread_id, schedule):
    messages = make_discord_messages(schedule)

    if not messages:
        send_message_to_thread(
            thread_id,
            "現在、表示対象の仲裁スケジュールはありません。",
        )
        return

    log(f"送信メッセージ数: {len(messages)}")

    for index, message in enumerate(messages, start=1):

        send_message_to_thread(
            thread_id,
            message,
        )

        log(
            f"送信完了: {index}/{len(messages)}"
        )

        time.sleep(0.5)


# ============================================================
# チャンネルごとの処理
# ============================================================

def send_schedule_to_channel(channel_id, schedule):
    """
    チャンネル単位で独立して処理する。

    旧スレッド削除と確認が完了しない限り、
    新しいスレッドは作成しない。
    """

    log("=" * 50)
    log(f"チャンネル処理開始: {channel_id}")

    # 旧スレッドを削除し、残っていないことを確認
    delete_old_threads(channel_id)

    # 確認後に新しいスレッドを作成
    thread_id = create_new_thread(channel_id)

    # スケジュール送信
    send_schedule_to_thread(
        thread_id,
        schedule,
    )

    log(f"チャンネル処理完了: {channel_id}")


def send_schedule_to_all_channels(schedule):
    """
    片方のチャンネルで失敗しても、
    もう片方のチャンネルの処理は続ける。
    """

    errors = []

    for channel_id in CHANNEL_IDS:

        try:
            send_schedule_to_channel(
                channel_id,
                schedule,
            )

        except Exception as error:

            errors.append({
                "channel_id": channel_id,
                "error": str(error),
            })

            log(
                f"チャンネル処理失敗: "
                f"{channel_id} / {error}"
            )

            continue

    if errors:

        error_text = "\n".join(
            f"{x['channel_id']}: {x['error']}"
            for x in errors
        )

        raise RuntimeError(
            "一部チャンネルで処理に失敗しました。\n"
            + error_text
        )


# ============================================================
# メイン処理
# ============================================================

def main():
    log("=" * 60)
    log("Warframe 仲裁スケジュール取得開始")
    log("=" * 60)

    if not BOT_TOKEN:
        raise RuntimeError(
            "DISCORD_BOT_TOKEN が設定されていません。"
        )

    if not CHANNEL_IDS:
        raise RuntimeError(
            "DiscordチャンネルIDが設定されていません。"
        )

    # ノード情報
    nodes = get_node_data()

    # 仲裁スケジュール
    schedule = get_arbitration_schedule(nodes)

    # Webサイト用JSON保存
    save_schedule_json(schedule)

    # Discord送信
    send_schedule_to_all_channels(schedule)

    log("=" * 60)
    log("すべての処理が完了しました。")
    log("=" * 60)


if __name__ == "__main__":
    main()
