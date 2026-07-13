#!/usr/bin/env python3
"""report-builder 的最小 smoke test（可獨立執行，渲染不需外部套件）。

執行：
    python skills/report-builder/tests/run_smoke.py
"""
import json
import sys
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
REPO = SKILL.parents[1]
sys.path.insert(0, str(SKILL / "scripts"))
sys.path.insert(0, str(REPO / "core"))

import build_report as rb  # noqa: E402


def check(condition, message):
    mark = "✓" if condition else "✗"
    print(f"  [{mark}] {message}")
    if not condition:
        raise SystemExit(f"smoke 失敗：{message}")


def main():
    spec = {
        "spec_version": "1.0", "kind": "report", "title": "區域銷售摘要報告",
        "formats": ["markdown", "html", "csv"],
        "sections": [
            {"type": "heading", "text": "各區域淨銷售額", "level": 2},
            {"type": "text", "text": "本報告彙整各區域的淨銷售額，並列出金額異常告警。"},
            {"type": "table", "caption": "各區淨銷售額（由大到小）",
             "records": [
                 {"region": "North", "net_total": 4220.0, "orders": 4},
                 {"region": "West", "net_total": 1870.0, "orders": 1},
                 {"region": "South", "net_total": 1300.0, "orders": 2},
                 {"region": "East", "net_total": 665.0, "orders": 1},
             ],
             "schema": [
                 {"name": "region", "dtype": "text", "semantic": "category", "nullable": False},
                 {"name": "net_total", "dtype": "number", "semantic": "currency", "nullable": False},
                 {"name": "orders", "dtype": "number", "semantic": "quantity", "nullable": False},
             ]},
            {"type": "metrics", "caption": "重點指標",
             "items": [{"label": "區域數", "value": 4}, {"label": "總淨額", "value": 8055.0}]},
            {"type": "alerts", "caption": "告警",
             "alerts": [{"severity": "warning", "message": "金額異常：A006（West）= 2200"}]},
            {"type": "image", "path": "chart.png", "caption": "各區淨銷售額長條圖"},
        ],
    }
    base_dir = SKILL

    print("1) 解析 sections（含 dataset 路徑載入、缺圖容錯）")
    doc = rb.build_document(spec, base_dir)
    types = [s["type"] for s in doc]
    check(types == ["heading", "text", "table", "metrics", "alerts", "image"],
          f"section 型別與順序：{types}")
    table = next(s for s in doc if s["type"] == "table")
    check(table["columns"] == ["region", "net_total", "orders"], "table 欄位由 schema 決定")
    check(len(table["rows"]) == 4, "table 4 列")
    image = next(s for s in doc if s["type"] == "image")
    check(image["exists"] is False, "缺少的圖檔被標記為不存在（容錯）")

    title = spec["title"]

    print("2) Markdown 渲染")
    md = rb.render_markdown(title, doc)
    check(title in md, "含標題")
    check("各區淨銷售額（由大到小）" in md, "含 table caption")
    check("North" in md and "4220" in md, "含表格資料")
    check("| region | net_total | orders |" in md, "markdown 表頭")
    check("**[WARNING]**" in md, "告警 severity")
    check("區域數" in md, "含 metrics")
    check("缺少圖檔" in md, "缺圖以文字標註")

    print("3) HTML 渲染")
    html = rb.render_html(title, doc)
    check("<table>" in html and "<td>North</td>" in html, "HTML 表格")
    check("[WARNING]" in html and "border-color:#e67e22" in html, "告警著色")

    print("4) CSV 渲染（table + metrics）")
    csv_text = rb.render_csv(title, doc)
    check("region,net_total,orders" in csv_text, "CSV 表頭")
    check("North,4220,4" in csv_text, "CSV 資料列")
    check("區域數,4" in csv_text, "CSV metrics")

    print("\n全部通過 ✓")


if __name__ == "__main__":
    main()
