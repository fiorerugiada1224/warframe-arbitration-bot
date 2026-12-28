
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
        print("===== 仲裁データ =====")
        print(text[:10000])

        await browser.close()
        return text


def extract_days(text):
    lines = [
        re.sub(r"\s+", " ", x).strip()
        for x in text.splitlines()
    ]

    date_re = re.compile(r"(20\d{2}-\d{2}-\d{2})")
    time_re = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")

    schedule = {}
    current_day = None
    current_time = None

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
                schedule[current_day].append(
                    (current_time, details)
                )
                current_time = None

    today = datetime.now(JST).date()
    selected = []

    for offset in range(7):
        target = today + timedelta(days=offset)
        day = target.strftime("%Y-%m-%d")

        rows = schedule.get(day, [])

        if rows:
            selected.append((day, rows))

    print("取得した日付:", list(schedule.keys()))
    print("投稿する日付:", [day for day, rows in selected])

    return selected


def chunk_message(day, rows):
    heading = f"**Warframe 仲裁｜{day}（日本時間）**"
    lines = [f"`{t}`　{mission}" for t, mission in rows]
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

    if not days:
        raise RuntimeError(
            "仲裁スケジュールを読み取れませんでした。"
            "GitHub Actionsのログを確認してください。"
        )

    for day, rows in days:
        for part in chunk_message(day, rows):
            post_to_discord(part)


if __name__ == "__main__":
    asyncio.run(main())
