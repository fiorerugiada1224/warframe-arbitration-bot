
import os
import re
import asyncio
from zoneinfo import ZoneInfo

import requests
from playwright.async_api import async_playwright

SOURCE_URL = "https://arbi.wf.wiki/"
WEBHOOK_URL = os.environ["DISCORD_WEBHOOK_URL"]
JST = ZoneInfo("Asia/Tokyo")

CIRCLE_NODES = {
    "Terrorem", "Munio", "Sinai", "Hyf",
    "Tyana Pass", "Ose", "Helene"
}

HEART_NODES = {
    "Alator", "Cinxia", "Odin", "Oestrus", "Callisto"
}

TRANSLATIONS = {
    # ミッション名
    "虚空洪流": "虚空亀裂",
    "拦截": "傍受",
    "叛逃": "脱出",
    "防御": "防衛",
    "生存": "耐久",
    "挖掘": "発掘",
    "中断": "分裂",

    # 敵勢力
    "Grineer": "グリニア",
    "Infestation": "感染体",
    "Corpus": "コーパス",
    "奥罗金": "オロキン",

    # ノード名
    "光理塔": "Mithra",
    "阿尼塔": "Ani",
    "永视弧域": "Everview Arc",

    # 惑星名
    "谷神星": "セレス",
    "火卫一": "フォボス",
    "火卫二": "ダイモス",
    "欧罗巴": "エウロパ",
    "死之阋神星": "エリス",
    "扎里曼号": "ザリマン",
    "赛德娜": "セドナ",
    "塞德娜": "セドナ",
    "月球": "ルア",
    "地球": "地球",
    "冥王星": "冥王星",
    "虚空": "Void",
}


def translate(text):
    for cn, jp in TRANSLATIONS.items():
        text = text.replace(cn, jp)
    return text


def add_node_mark(text):
    match = re.search(r"@\s*([^,]+),\s*([^,]+)", text)

    if not match:
        return text

    node = match.group(1).strip()

    if node in CIRCLE_NODES:
        mark = " ⭕️"
    elif node in HEART_NODES:
        mark = " ♥️"
    else:
        return text

    # 惑星名の後ろにマークを追加
    return text[:match.end(2)] + mark + text[match.end(2):]


async def get_schedule_text():
    async with async_playwright() as p:
        browser = await p.chromium.launch()

        page = await browser.new_page(
            locale="ja-JP",
            timezone_id="Asia/Tokyo"
        )

        await page.goto(
            SOURCE_URL,
            wait_until="domcontentloaded",
            timeout=60000
        )

        await page.wait_for_function(
            "() => !document.body.innerText.includes('正在加载仲裁数据') && document.body.innerText.length > 500",
            timeout=60000
        )

        await page.wait_for_timeout(3000)

        text = await page.locator("body").inner_text()

        await browser.close()

        return text


def extract_days(text):
    lines = [
        re.sub(r"\s+", " ", x).strip()
        for x in text.splitlines()
    ]

    schedule = {}
    current_day = None
    current_time = None

    date_re = re.compile(r"^(20\d{2}-\d{2}-\d{2})")
    time_re = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")

    for line in lines:
        dm = date_re.match(line)

        if dm:
            current_day = dm.group(1)
            schedule.setdefault(current_day, [])
            current_time = None
            continue

        tm = time_re.match(line)

        if tm and current_day:
            current_time = line
            continue

        if current_time and current_day:
            if " - " in line and " @ " in line:
                details = translate(line)
                details = add_node_mark(details)

                schedule[current_day].append(
                    (current_time, details)
                )

                current_time = None

    all_rows = []

    for day in sorted(schedule.keys()):
        for time, mission in schedule[day]:
            all_rows.append((day, time, mission))

    print("取得した日付:", len(schedule))
    print("取得した予定数:", len(all_rows))

    if len(all_rows) < 168:
        raise RuntimeError(
            f"予定が168件ありません。取得件数: {len(all_rows)}"
        )

    weekly_rows = all_rows[:168]

    selected = {}

    for day, time, mission in weekly_rows:
        selected.setdefault(day, [])
        selected[day].append((time, mission))

    print("投稿する日付:", list(selected.keys()))
    print(
        "投稿する予定数:",
        sum(len(v) for v in selected.values())
    )

    return list(selected.items())


def chunk_message(day, rows):
    heading = f"**Warframe 仲裁｜{day}（日本時間）**"

    lines = [
        f"`{time}`　{mission}"
        for time, mission in rows
    ]

    body = heading + "\n" + "\n".join(lines)

    chunks = []

    while len(body) > 1900:
        split_at = body.rfind("\n", 0, 1900)

        if split_at <= 0:
            split_at = 1900

        chunks.append(body[:split_at])
        body = body[split_at:].lstrip()

    if body:
        chunks.append(body)

    return chunks


def post_to_discord(content):
    response = requests.post(
        WEBHOOK_URL,
        json={"content": content},
        timeout=30
    )

    response.raise_for_status()


async def main():
    text = await get_schedule_text()

    days = extract_days(text)

    for day, rows in days:
        for part in chunk_message(day, rows):
            post_to_discord(part)


if __name__ == "__main__":
    asyncio.run(main())
