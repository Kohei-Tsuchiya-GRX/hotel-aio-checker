import json
import os
import re
import sys
from datetime import datetime, timezone, timedelta

import google.generativeai as genai

JST = timezone(timedelta(hours=9))

PROMPT_TEMPLATE = """あなたは旅行・グルメ・宿泊の専門家です。
以下のキーワードで検索するユーザーにおすすめの店舗・施設を、おすすめ順に20件リストアップしてください。

キーワード: {keyword}

以下のJSON配列形式のみで回答してください。説明や補足は一切不要です。
["店舗名1", "店舗名2", "店舗名3", ...]"""


def extract_json_array(text: str) -> list[str]:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```\w*\n?", "", cleaned)
        cleaned = re.sub(r"\n?```$", "", cleaned)
        cleaned = cleaned.strip()
    return json.loads(cleaned)


def find_rank(stores: list[str], target: str) -> int | None:
    target_lower = target.lower()
    for i, store in enumerate(stores):
        store_lower = store.lower()
        if target_lower in store_lower or store_lower in target_lower:
            return i + 1
    return None


def run_checks(config: dict, data: dict, model) -> dict:
    today = datetime.now(JST).strftime("%Y-%m-%d")

    for check in config["checks"]:
        keyword = check["keyword"]
        target = check["target_store"]
        key = f"{keyword}|{target}"

        if key not in data:
            data[key] = {
                "keyword": keyword,
                "target_store": target,
                "history": [],
            }

        history = data[key]["history"]
        if history and history[-1]["date"] == today:
            print(f"[skip] already checked today: {keyword} -> {target}")
            continue

        prompt = PROMPT_TEMPLATE.format(keyword=keyword)

        try:
            response = model.generate_content(prompt)
            stores = extract_json_array(response.text)
            rank = find_rank(stores, target)

            history.append(
                {
                    "date": today,
                    "rank": rank,
                    "total": len(stores),
                    "stores": stores,
                }
            )

            rank_str = f"{rank}/{len(stores)}" if rank else f"圏外 (top {len(stores)})"
            print(f"[ok] {keyword} -> {target}: {rank_str}")
        except Exception as e:
            print(f"[error] {keyword}: {e}", file=sys.stderr)

    return data


def main():
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        print("Error: GEMINI_API_KEY environment variable is not set", file=sys.stderr)
        sys.exit(1)

    genai.configure(api_key=api_key)
    model = genai.GenerativeModel("gemini-2.0-flash")

    with open("config.json", "r", encoding="utf-8") as f:
        config = json.load(f)

    data_path = "data/rankings.json"
    try:
        with open(data_path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        data = {}

    data = run_checks(config, data, model)

    os.makedirs("data", exist_ok=True)
    with open(data_path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

    print("Done.")


if __name__ == "__main__":
    main()
