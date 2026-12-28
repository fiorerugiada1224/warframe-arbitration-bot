import os
import re
import asyncio
from datetime import datetime
from zoneinfo import ZoneInfo

import requests
from playwright.async_api import async_playwright

SOURCE_URL = "https://arbi.wf.wiki/"
WEBHOOK_URL = os.environ["DISCORD_WEBHOOK_URL"]
JST = ZoneInfo("Asia/Tokyo")

async def get_schedule_text():
    async with async_playwright() as p:
        browser = await p.chromium.launch()
        page = await browser.new_page(locale="ja-JP", timezone_id="Asia/Tokyo")
        await page.goto(SOURCE_URL, wait_until="domcontentloaded", timeout=60000)
        # The schedule is populated client-side; wait for the loading message to disappear.
        await page.wait_for_function(
            "() => !document.body.innerText.includes('正在加载仲裁数据') && document.body.innerText.length > 500",
            timeout=60000
        )
        text = await page.locator("body").inner_text()
        print(text[:5000])
        await browser.close()
        return text

def extract_days(text):
    """Parse the visible weekly schedule. Keep only the next seven calendar days."""
    lines = [re.sub(r"\s+", " ", x).strip() for x in text.splitlines()]
    days = []
    current_day = None
    current_time = None
    entries = []

    date_re = re.compile(r"^(20\d{2}-\d{2}-\d{2})")
    time_re = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")

    for i, line in enumerate(lines):
        dm = date_re.match(line)
        if dm:
                    if current_time and current_day and line:
            # Skip labels / UI text; mission rows normally contain " - " and " @ ".
            if " - " in line and " @ " in line:
                details = line

                                translations = {
                    # ミッション名
                    "拦截": "傍受",
                    "叛逃": "脱出",
                    "防御": "防衛",
                    "生存": "耐久",
                    "挖掘": "発掘",
                    "中断": "分裂",
                    "虚空洪流": "VOID洪流",

                    # 敵勢力
                    "Grineer": "グリニア",
                    "Infestation": "感染体",
                    "Corpus": "コーパス",
                    "奥罗金": "オロキン",

                    # 惑星・エリア
                    "谷神星": "セレス",
                    "火卫一": "フォボス",
                    "虚空": "VOID",
                    "地球": "地球",
                    "金星": "金星",
                    "水星": "水星",
                    "火星": "火星",
                    "木星": "木星",
                    "土星": "土星",
                    "天王星": "天王星",
                    "海王星": "海王星",
                    "冥王星": "冥王星",
                    "欧罗巴": "エウロパ",
                    "火卫二": "ダイモス",
                    "死之阋神星": "エリス",
                    "扎里曼号": "ザリマン",
                    "赛德娜": "セドナ",
                    "塞德娜": "セドナ",
                }

                for cn, jp in translations.items():
                    details = details.replace(cn, jp)

                entries.append((current_time, details))
                current_time = None
            elif line in ("未评级", "A", "A+", "A-", "S", "C"):
                continue

    if current_day and entries:
        days.append((current_day, entries))

    today = datetime.now(JST).date()
    selected = []
    for day, rows in days:
        try:
            d = datetime.strptime(day, "%Y-%m-%d").date()
        except ValueError:
            continue
        delta = (d - today).days
        if 0 <= delta < 7:
            selected.append((day, rows))

    # Ensure seven consecutive dates are represented where the source has them.
    return selected

def chunk_message(day, rows):
    heading = f"**Warframe 仲裁｜{day}（日本時間）**"
    lines = [f"`{t}`　{mission}" for t, mission in rows]
    body = heading + "\n" + "\n".join(lines)
    # Discord webhook content limit is 2000 characters.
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
    response = requests.post(WEBHOOK_URL, json={"content": content}, timeout=30)
    response.raise_for_status()

async def main():
    text = await get_schedule_text()
    days = extract_days(text)
    if not days:
        raise RuntimeError("仲裁スケジュールを読み取れませんでした。サイトの表示形式が変わった可能性があります。")
    for day, rows in days:
        for part in chunk_message(day, rows):
            post_to_discord(part)
    post_to_discord(f"情報元: {SOURCE_URL}")

if __name__ == "__main__":
    asyncio.run(main())
