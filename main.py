
import os
import re
import json
import asyncio
from datetime import datetime
from zoneinfo import ZoneInfo

import requests
from playwright.async_api import async_playwright

SOURCE_URL = "https://arbi.wf.wiki/"
JST = ZoneInfo("Asia/Tokyo")

CIRCLE_NODES = {
    "Terrorem", "Munio", "Sinai", "Hyf",
    "Tyana Pass", "Ose", "Helene"
}

HEART_NODES = {
    "Alator", "Cinxia", "Odin", "Oestrus", "Callisto"
}

TRANSLATIONS = {
    "拦截": "傍受",
    "叛逃": "脱出",
    "防御": "防衛",
    "生存": "耐久",
    "挖掘": "発掘",
    "中断": "分裂",
    "虚空洪流": "虚空亀裂",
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
    "虚空": "Void",
    "月球": "ルア",
    "冥王星": "冥王星",
    "海王星": "海王星",
    "天王星": "天王星",
    "土星": "土星",
    "木星": "木星",
    "金星": "金星",
    "地球": "地球",
    "水星": "水星",
    "火星": "火星",
    "光理塔": "Mithra",
    "阿尼塔": "Ani",
    "永视弧域": "Everview Arc",
}


def translate(text):
    for original, japanese in TRANSLATIONS.items():
        text = text.replace(original, japanese)
    return text


def add_node_mark(text):
    match = re.search(r"@\s*([^,]+),\s*([^,\n]+)", text)

    if not match:
        return text

    node = match.group(1).strip()

    if node in CIRCLE_NODES:
        mark = " ⭕️"
    elif node in HEART_NODES:
        mark = " ♥️"
    else:
        return text

    # 惑星名の後ろにマークを付ける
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
            timeout=90000
        )

        await page.wait_for_function(
            """() => {
                const t = document.body.innerText;
                return t.includes("未来范围") &&
                       (t.includes("168 条") || t.includes("168"));
            }""",
            timeout=90000
        )

        await page.wait_for_timeout(3000)
        text = await page.locator("body").inner_text()
        await browser.close()

        return text


def extract_schedule(text):
    lines = [
        re.sub(r"\s+", " ", line).strip()
        for line in text.splitlines()
        if line.strip()
    ]

    date_re = re.compile(r"(20\d{2}-\d{2}-\d{2})")
    time_re = re.compile(r"(?<!\d)([01]\d|2[0-3]):([0-5]\d)(?!\d)")
    mission_re = re.compile(
        r"(.+?)\s+-\s+(.+?)\s+@\s+([^,]+),\s*(.+)"
    )

    rows = []
    current_day = None
    pending_time = None

    for line in lines:
        date_match = date_re.search(line)

        if date_match and not time_re.search(line):
            current_day = date_match.group(1)
            pending_time = None
            continue

        time_match = time_re.search(line)

        if time_match:
            time_value = time_match.group(0)
            after_time = line[time_match.end():].strip()

            if after_time:
                mission_match = mission_re.search(after_time)
                if mission_match and current_day:
                    mission = translate(after_time)
                    mission = add_node_mark(mission)
                    rows.append({
                        "date": current_day,
                        "time": time_value,
                        "mission": mission
                    })
                    pending_time = None
                    continue

            pending_time = time_value
            continue

        if pending_time and current_day:
            mission_match = mission_re.search(line)

            if mission_match:
                mission = translate(line)
                mission = add_node_mark(mission)

                rows.append({
                    "date": current_day,
                    "time": pending_time,
                    "mission": mission
                })

                pending_time = None

    # 同じ時刻・同じ日付の重複を除く
    unique = {}
    for row in rows:
        key = (row["date"], row["time"])
        unique[key] = row

    rows = sorted(
        unique.values(),
        key=lambda r: (r["date"], r["time"])
    )

    print("取得した予定数:", len(rows))

    if len(rows) < 160:
        raise RuntimeError(
            f"予定の取得が不完全です。取得件数: {len(rows)}。サイトの表示形式を確認してください。"
        )

    # 168件を超えた場合は先頭168件
    rows = rows[:168]

    if len(rows) != 168:
        raise RuntimeError("168件の予定を取得できませんでした。")

    return rows


def create_site(rows):
    os.makedirs("site", exist_ok=True)

    data = {
        "updated": datetime.now(JST).strftime("%Y-%m-%d %H:%M"),
        "source": SOURCE_URL,
        "schedule": rows
    }

    with open(
        "site/schedule.json",
        "w",
        encoding="utf-8"
    ) as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

    print("サイト用データを作成しました。")


def main():
    text = asyncio.run(get_schedule_text())
    rows = extract_schedule(text)
    create_site(rows)


if __name__ == "__main__":
    main()
