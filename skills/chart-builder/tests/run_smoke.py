#!/usr/bin/env python3
"""chart-builder 的最小 smoke test（可獨立執行）。

- 純邏輯部分（欄位檢查、聚合準備）不需任何繪圖套件即可驗證。
- 若已安裝 matplotlib 與 jsonschema，會實際渲染一張 PNG 並確認產生檔案。

執行：
    python skills/chart-builder/tests/run_smoke.py
"""
import json
import sys
import tempfile
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
REPO = SKILL.parents[1]
sys.path.insert(0, str(SKILL / "scripts"))
sys.path.insert(0, str(REPO / "core"))

import render_chart as rc  # noqa: E402


def check(condition, message):
    mark = "✓" if condition else "✗"
    print(f"  [{mark}] {message}")
    if not condition:
        raise SystemExit(f"smoke 失敗：{message}")


def main():
    dataset = {
        "records": [
            {"order_id": "A001", "region": "North", "amount": 1200, "discount_pct": 0.1, "created_date": "2026-01-01", "paid": True},
            {"order_id": "A002", "region": "South", "amount": 800, "discount_pct": 0.0, "created_date": "2026-01-02", "paid": False},
            {"order_id": "A003", "region": "North", "amount": 1500, "discount_pct": 0.2, "created_date": "2026-01-02", "paid": True},
            {"order_id": "A004", "region": "East", "amount": 700, "discount_pct": 0.05, "created_date": "2026-01-03", "paid": True},
            {"order_id": "A005", "region": "North", "amount": 950, "discount_pct": 0.0, "created_date": "2026-01-04", "paid": False},
            {"order_id": "A006", "region": "West", "amount": 2200, "discount_pct": 0.15, "created_date": "2026-01-05", "paid": True},
            {"order_id": "A007", "region": "South", "amount": 500, "discount_pct": 0.0, "created_date": "2026-01-06", "paid": False},
            {"order_id": "A008", "region": "North", "amount": 1100, "discount_pct": 0.1, "created_date": "2026-01-07", "paid": True},
        ],
        "schema": [
            {"name": "order_id", "dtype": "text", "semantic": "id", "nullable": False},
            {"name": "region", "dtype": "text", "semantic": "category", "nullable": False},
            {"name": "amount", "dtype": "number", "semantic": "currency", "nullable": False},
            {"name": "discount_pct", "dtype": "number", "semantic": "percentage", "nullable": False},
            {"name": "created_date", "dtype": "datetime", "semantic": "date", "nullable": False},
            {"name": "paid", "dtype": "bool", "semantic": "boolean", "nullable": False},
        ],
        "meta": {"source": "fixture", "rows": 8, "generated_at": "2026-07-11T00:00:00"},
    }
    colnames = {c["name"] for c in dataset["schema"]}

    print("1) 聚合準備（bar: sum amount by region，不排序）")
    spec = {"spec_version": "1.0", "kind": "chart", "chart_type": "bar",
            "x": "region", "y": "amount", "aggregate": "sum"}
    rc._check_columns(spec, colnames)
    p = rc._prepare(dataset["records"], spec)
    check(p["x"] == ["North", "South", "East", "West"], f"x 依首次出現排序：{p['x']}")
    check(p["series"][0]["y"] == [4750.0, 1300.0, 700.0, 2200.0],
          f"各區加總正確：{p['series'][0]['y']}")

    print("2) sort=y 由大到小")
    p2 = rc._prepare(dataset["records"], {**spec, "sort": "y"})
    check(p2["x"] == ["North", "West", "South", "East"], f"依 y 由大到小：{p2['x']}")

    print("3) 參照不存在欄位 -> 報錯")
    try:
        rc._check_columns({"chart_type": "bar", "x": "nope", "y": "amount"}, colnames)
        check(False, "應對不存在欄位報錯")
    except ValueError:
        check(True, "不存在欄位如預期報錯")

    print("3b) 新圖型的資料準備（pareto / radar / heatmap）")
    par = rc._prepare(dataset["records"],
                      {"chart_type": "pareto", "x": "region", "y": "amount", "aggregate": "sum"})
    check(par["x"] == ["North", "West", "South", "East"], f"pareto 依 y 由大到小：{par['x']}")
    check(par["values"][0] == 4750.0 and par["cum_pct"][-1] == 100.0,
          f"pareto 累積百分比至 100：{par['cum_pct']}")
    rad = rc._prepare(dataset["records"],
                      {"chart_type": "radar", "x": "region", "y": "amount", "aggregate": "sum"})
    check(rad["axes"] == ["North", "South", "East", "West"], "radar 各軸=區域")
    check(rad["series"][0]["values"] == [4750.0, 1300.0, 700.0, 2200.0], "radar 值對齊各軸")
    hm = rc._prepare(dataset["records"],
                     {"chart_type": "heatmap", "x": "region", "y": "paid", "value": "amount", "aggregate": "sum"})
    check(len(hm["cols"]) == 4 and len(hm["rows"]) == 2,
          f"heatmap 維度 4x2：{len(hm['cols'])}x{len(hm['rows'])}")

    print("4) 實際渲染（若已安裝 matplotlib + jsonschema）")
    try:
        import matplotlib  # noqa: F401
    except ImportError:
        print("     (略過：未安裝 matplotlib)")
        print("\n純邏輯部分通過 ✓")
        return
    chart_spec = {
        "spec_version": "1.0", "kind": "chart", "chart_type": "bar", "backend": "matplotlib",
        "x": "region", "y": "amount", "aggregate": "sum", "sort": "y",
        "title": "各區域銷售額", "x_label": "區域", "y_label": "銷售額",
    }
    out = Path(tempfile.mkdtemp()) / "chart.png"
    try:
        rc.build_chart(dataset, chart_spec, str(out))
    except RuntimeError as exc:  # 多半是缺 jsonschema（validate_dataset 需要）
        print(f"     (略過渲染：{exc})")
        print("\n純邏輯部分通過 ✓")
        return
    check(out.is_file() and out.stat().st_size > 0, f"產生非空 PNG：{out}（{out.stat().st_size} bytes）")
    out.unlink()

    print("\n全部通過 ✓")


if __name__ == "__main__":
    main()
