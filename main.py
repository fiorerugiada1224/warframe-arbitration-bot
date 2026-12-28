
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
    match = re.search(
        r"@\s*([^,，]+)[,，]\s*([^,，]+)",
        text
    )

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
    return (
        text[:match.end(2)]
        + mark
        + text[match.end(2):]
    )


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

        # 仲裁データの読み込みを待つ
        await page.wait_for_function(
            """() => {
                const text = document.body.innerText;
                return text.length > 300 &&
                       !text.includes('正在加载仲裁数据');
            }""",
            timeout=90000
        )

        await page.wait_for_timeout(5000)

        # ページをスクロールして表示内容を収集
        snapshots = await page.evaluate("""
        async () => {
            const sleep = ms =>
                new Promise(resolve => setTimeout(resolve, ms));

            const snapshots = [];
            const elements = [
                document.scrollingElement,
                ...Array.from(document.querySelectorAll("*"))
                    .filter(el =>
                        el.scrollHeight > el.clientHeight + 100
                    )
            ];

            const targets = [...new Set(elements)]
                .filter(Boolean)
                .sort((a, b) =>
                    b.scrollHeight - a.scrollHeight
                );

            for (const el of targets.slice(0, 8)) {
                const max = el.scrollHeight - el.clientHeight;
                const step = Math.max(200, Math.floor(
                    el.clientHeight * 0.65
                ));

                for (let y = 0; y <= max; y += step) {
                    el.scrollTop = y;
                    await sleep(350);
                    snapshots.push(document.body.innerText);
                }

                el.scrollTop = max;
                await sleep(500);
                snapshots.push(document.body.innerText);

                el.scrollTop = 0;
            }

            window.scrollTo(0, 0);
            await sleep(300);

            snapshots.push(document.body.innerText);

            return snapshots;
        }
        """)

        await browser.close()

        # 画面ごとの文章を重複を減らして結合
        collected = []
        seen = set()

        for snapshot in snapshots:
            for line in snapshot.splitlines():
                line = re.sub(r"\\s+", " ", line).strip()

                if line and line not in seen:
                    seen.add(line)
                    collected.append(line)

        result = "\n".join(collected)

        print("取得した画面数:", len(snapshots))
        print("取得したテキスト行数:", len(collected))

        return result


def extract_schedule(text):
    lines = [
        re.sub(r"\s+", " ", line).strip()
        for line in text.splitlines()
        if line.strip()
    ]

    date_re = re.compile(
        r"(20\d{2})[-/年](\d{1,2})[-/月](\d{1,2})日?"
    )

    time_re = re.compile(
        r"(?<!\d)([01]?\d|2[0-3]):([0-5]\d)(?!\d)"
    )

    rows = []
    current_day = None

    i = 0

    while i < len(lines):
        line = lines[i]

        # 日付を検出
        date_match = date_re.search(line)

        if date_match:
            year = int(date_match.group(1))
            month = int(date_match.group(2))
            day = int(date_match.group(3))

            current_day = (
                f"{year:04d}-{month:02d}-{day:02d}"
            )

        # 時刻を検出
        time_match = time_re.search(line)

        if time_match and current_day:
            time_value = time_match.group(0)

            # 同じ行にミッションがある場合
            details = line[time_match.end():].strip()

            if "@" not in details:
                details = ""

                # 次の数行からミッション内容を探す
                for j in range(i + 1, min(i + 5, len(lines))):
                    candidate = lines[j]

                    # 次の時刻や日付が来たら終了
                    if time_re.search(candidate):
                        break

                    if date_re.search(candidate):
                        break

                    if "@" in candidate and " - " in candidate:
                        details = candidate
                        break

            if details and "@" in details and " - " in details:
                details = translate(details)
                details = add_node_mark(details)

                rows.append({
                    "date": current_day,
                    "time": time_value,
                    "mission": details
                })

        i += 1

    # 日付と時刻で重複を除去
    unique = {}

    for row in rows:
        key = (row["date"], row["time"])
        unique[key] = row

    rows = sorted(
        unique.values(),
        key=lambda row: (
            row["date"],
            row["time"]
        )
    )

    dates = sorted(set(row["date"] for row in rows))

    print("取得した日付数:", len(dates))
    print("取得した予定数:", len(rows))

    if len(rows) < 100 or len(dates) < 7:
        print("---- 取得内容の確認 ----")
        for line in lines[:150]:
            print(line)

        raise RuntimeError(
            "予定の取得が不完全です。"
            f"取得件数: {len(rows)}、"
            f"取得日数: {len(dates)}。"
            "予定を不完全なまま公開しないため停止しました。"
        )

    return rows[:168]


def create_site(rows):
    os.makedirs("site", exist_ok=True)

    data = {
        "updated": datetime.now(JST).strftime(
            "%Y-%m-%d %H:%M"
        ),
        "schedule": rows
    }

    with open(
        "site/schedule.json",
        "w",
        encoding="utf-8"
    ) as file:
        json.dump(
            data,
            file,
            ensure_ascii=False,
            indent=2
        )

    print("サイト用データを作成しました。")


def main():
    text = asyncio.run(get_schedule_text())

    rows = extract_schedule(text)

    create_site(rows)

    print("仲裁スケジュールの作成が完了しました。")


if __name__ == "__main__":
    main()
