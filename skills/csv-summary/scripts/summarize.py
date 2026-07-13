#!/usr/bin/env python3
"""替 CSV 檔產生統計摘要，輸出 JSON。只用 Python 標準函式庫。

用法:
    python summarize.py <csv 檔案路徑> [--top N] [--delimiter ,]

輸出:
    一段 JSON，包含資料規模與每個欄位的型別、缺漏、統計資訊。
"""
import argparse
import csv
import json
import statistics
import sys
from collections import Counter


def is_number(value):
    if value is None or value == "":
        return False
    try:
        float(value)
        return True
    except ValueError:
        return False


def summarize(path, top_n=5, delimiter=","):
    with open(path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f, delimiter=delimiter)
        fieldnames = reader.fieldnames or []
        rows = list(reader)

    summary = {
        "file": path,
        "rows": len(rows),
        "columns": len(fieldnames),
        "fields": {},
    }

    for col in fieldnames:
        values = [r.get(col, "") for r in rows]
        non_empty = [v for v in values if v not in (None, "")]
        missing = len(values) - len(non_empty)

        numeric = all(is_number(v) for v in non_empty) and len(non_empty) > 0
        field = {
            "dtype": "number" if numeric else "text",
            "missing": missing,
            "missing_pct": round(missing / len(values) * 100, 2) if values else 0.0,
        }

        if numeric:
            nums = [float(v) for v in non_empty]
            field["min"] = min(nums)
            field["max"] = max(nums)
            field["mean"] = round(statistics.mean(nums), 4)
        else:
            counts = Counter(non_empty)
            field["unique"] = len(counts)
            field["top_values"] = [
                {"value": val, "count": cnt} for val, cnt in counts.most_common(top_n)
            ]

        summary["fields"][col] = field

    return summary


def main():
    parser = argparse.ArgumentParser(description="替 CSV 檔產生統計摘要")
    parser.add_argument("path", help="CSV 檔案路徑")
    parser.add_argument("--top", type=int, default=5, help="類別欄位顯示的 top 值數量")
    parser.add_argument("--delimiter", default=",", help="欄位分隔符號，預設為逗號")
    args = parser.parse_args()

    try:
        result = summarize(args.path, top_n=args.top, delimiter=args.delimiter)
    except FileNotFoundError:
        print(f"找不到檔案: {args.path}", file=sys.stderr)
        sys.exit(1)

    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
