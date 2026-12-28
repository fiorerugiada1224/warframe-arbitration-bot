
import os
import re
import asyncio
from datetime import datetime, timedelta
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
    "虚空洪流": "VOID洪流",
    "拦截": "傍受",
    "叛逃": "脱出",
    "防御": "防衛",
    "生存": "耐久",
    "挖掘": "発掘",
    "中断": "分裂",
    "Grineer": "グリニア",
    "Infestation": "感染体",
    "Corpus": "コーパス",
    "奥罗金": "オロキン",
    "谷神星": "セレス",
    "火卫一": "フォボス",
    "火卫二": "ダイモス",
    "欧罗巴": "エウロパ",
    "死之阋神星": "エリス",
    "扎里曼号": "ザリマン",
    "赛德娜": "セドナ",
    "塞德娜": "セドナ",
    "虚空": "VOID",
}


def translate(text):
    for cn, jp in TRANSLATIONS.items():
        text = text.replace(cn, jp)
    return text


def add_node_mark(text):
    match = re.search(r"@\s*([^,]+)", text)

    if not match:
        return text

    node = match.group(1).strip()

    if node in CIRCLE_NODES:
        mark = " ○"
    elif node in HEART_NODES:
        mark = " ♥️"
    else:
        return text

    start, end = match.span(1)
    return text[:end] + mark + text[end:]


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

    date_re = re.compile(r"(20\d{2}-\d{2}-\d{2})")
    time_re = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")

    for line in lines:
        dm = date_re.search(line)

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

    start = datetime.now(JST).replace(
        minute=0,
        second=0,
        microsecond=0
    )
    end = start + timedelta(days=7)

    selected = []

    for day, rows in schedule.items():
        valid_rows = []

        for time, mission in rows:
            slot = datetime.strptime(
                f"{day} {time}",
                "%Y-%m-%d %H:%M"
            ).replace(tzinfo=JST)

            if start <= slot < end:
                valid_rows.append((time, mission))

        if valid_rows:
            selected.append((day, valid_rows))

    selected.sort(key=lambda x: x[0])

    total = sum(len(rows) for day, rows in selected)

    print("取得日数:", len(selected))
    print("取得任务数:", total)

    if total == 0:
        raise RuntimeError("仲裁データを取得できませんでした。")

    return selected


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
