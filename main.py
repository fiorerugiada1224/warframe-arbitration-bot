
import os
import re
import json
import asyncio
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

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

    return (
        text[:match.end(2)]
        + mark
        + text[match.end(2):]
    )


async def get_schedule_data():
    async with async_playwright() as p:
        browser = await p.chromium.launch()

        page = await browser.new_page(
            locale="zh-CN",
            timezone_id="Asia/Tokyo",
            viewport={"width": 1440, "height": 1000}
        )

        await page.goto(
            SOURCE_URL,
            wait_until="domcontentloaded",
            timeout=90000
        )

        await page.wait_for_timeout(5000)

        # 7日表示に切り替える
        seven_day_button = page.get_by_text(
            "7天",
            exact=True
        ).first

        await seven_day_button.click(timeout=15000)

        await page.wait_for_timeout(5000)

        # 7日分の予定を含む行をDOMから取得
        records = await page.evaluate("""
        () => {
            const elements = Array.from(
                document.querySelectorAll("body *")
            );

            const candidates = [];

            for (const el of elements) {
                const text = (el.innerText || "")
                    .replace(/\\s+/g, " ")
                    .trim();

                if (
                    text.length > 10 &&
                    text.length < 300 &&
                    /(?:[01]?\\d|2[0-3]):[0-5]\\d/.test(text) &&
                    text.includes("@") &&
                    text.includes("-")
                ) {
                    candidates.push({
                        text: text,
                        order: elements.indexOf(el)
                    });
                }
            }

            // 小さい要素を優先して重複を除く
            candidates.sort(
                (a, b) => a.text.length - b.text.length
            );

            const result = [];
            const seen = new Set();

            for (const item of candidates) {
                const key = item.text;

                if (!seen.has(key)) {
                    seen.add(key);
                    result.push(item);
                }
            }

            // DOM上の並び順に戻す
            result.sort((a, b) => a.order - b.order);

            return {
                records: result.map(x => x.text),
                body: document.body.innerText
            };
        }
        """)

        await browser.close()

        print("7日表示への切り替え後に取得した行数:",
              len(records["records"]))

        return records


def extract_schedule(data):
    raw_records = data["records"]
    body = data["body"]

    date_match = re.search(
        r"(20\d{2})-(\d{2})-(\d{2})",
        body
    )

    if not date_match:
        raise RuntimeError("開始日を取得できませんでした。")

    current_date = datetime(
        int(date_match.group(1)),
        int(date_match.group(2)),
        int(date_match.group(3))
    ).date()

    rows = []
    previous_minutes = None

    for raw in raw_records:
        text = re.sub(r"\s+", " ", raw).strip()

        time_match = re.search(
            r"(?<!\d)([01]?\d|2[0-3]):([0-5]\d)(?!\d)",
            text
        )

        mission_match = re.search(
            r"([^@]+-\s*.+?@\s*.+)",
            text
        )

        if not time_match or not mission_match:
            continue

        hour = int(time_match.group(1))
        minute = int(time_match.group(2))
        time_value = f"{hour:02d}:{minute:02d}"

        minutes = hour * 60 + minute

        # 23時から0時に変わったら翌日
        if (
            previous_minutes is not None
            and minutes < previous_minutes
        ):
            current_date += timedelta(days=1)

        previous_minutes = minutes

        mission = mission_match.group(1).strip()
        mission = translate(mission)
        mission = add_node_mark(mission)

        rows.append({
            "date": current_date.strftime("%Y-%m-%d"),
            "time": time_value,
            "mission": mission
        })

    # 同じ予定の重複を除く
    unique = {}

    for row in rows:
        key = (row["date"], row["time"])
        unique[key] = row

    rows = sorted(
        unique.values(),
        key=lambda x: (x["date"], x["time"])
    )

    dates = sorted(set(row["date"] for row in rows))

    print("取得した日付数:", len(dates))
    print("取得した予定数:", len(rows))

    for row in rows[:10]:
        print(row)

    if len(rows) != 168 or len(dates) < 7:
        raise RuntimeError(
            "7日分の取得に失敗しました。"
            f"取得件数: {len(rows)}、"
            f"取得日数: {len(dates)}。"
            "不完全な予定は公開しません。"
        )

    return rows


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
    data = asyncio.run(get_schedule_data())
    rows = extract_schedule(data)
    create_site(rows)

    print("仲裁スケジュールの作成が完了しました。")


if __name__ == "__main__":
    main()
