#!/usr/bin/env python3
"""tabular-profile 的最小 smoke test（可獨立執行）。

執行：
    python skills/tabular-profile/tests/run_smoke.py
（需要 jsonschema：pip install jsonschema；skill_core 會自動被尋得）
"""
import json
import sys
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
REPO = SKILL.parents[1]
sys.path.insert(0, str(SKILL / "scripts"))
sys.path.insert(0, str(REPO / "core"))

import profile as pf  # noqa: E402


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
            {"order_id": "A004", "region": "East", "amount": None, "discount_pct": 0.05, "created_date": "2026-01-03", "paid": True},
            {"order_id": "A005", "region": "North", "amount": 950, "discount_pct": 0.0, "created_date": "2026-01-04", "paid": False},
            {"order_id": "A006", "region": "West", "amount": 2200, "discount_pct": 0.15, "created_date": "2026-01-05", "paid": True},
            {"order_id": "A007", "region": "South", "amount": 500, "discount_pct": 0.0, "created_date": "2026-01-06", "paid": False},
            {"order_id": "A008", "region": "North", "amount": 1100, "discount_pct": 0.1, "created_date": "2026-01-07", "paid": True},
        ],
        "schema": [
            {"name": "order_id", "dtype": "text", "semantic": "id", "nullable": False},
            {"name": "region", "dtype": "text", "semantic": "category", "nullable": False},
            {"name": "amount", "dtype": "number", "semantic": "currency", "nullable": True},
            {"name": "discount_pct", "dtype": "number", "semantic": "percentage", "nullable": False},
            {"name": "created_date", "dtype": "datetime", "semantic": "date", "nullable": False},
            {"name": "paid", "dtype": "bool", "semantic": "boolean", "nullable": False},
        ],
        "meta": {"source": "fixture", "rows": 8, "generated_at": "2026-07-11T00:00:00"},
    }

    print("1) 產生 profile（含契約驗證）")
    prof = pf.build_profile(dataset, top_n=5)
    by_name = {c["name"]: c for c in prof["columns"]}

    check(prof["shape"] == {"rows": 8, "columns": 6}, "shape 8x6")
    check(prof["completeness"]["missing_cells"] == 1, "missing_cells == 1（只有 amount 缺 1）")
    check(prof["completeness"]["missing_pct"] == 2.08, "missing_pct == 2.08")
    check(prof["duplicate_rows"] == 0, "無重複列")

    print("2) 數值欄統計（amount）")
    amt = by_name["amount"]
    check(amt["count"] == 7 and amt["missing"] == 1, "amount count=7, missing=1")
    check(amt["missing_pct"] == 12.5, "amount missing_pct=12.5")
    check(amt["min"] == 500.0 and amt["max"] == 2200.0, "amount min=500, max=2200")
    check("mean" in amt and "median" in amt and "std" in amt, "amount 有 mean/median/std")

    print("3) 類別欄 top values（region）")
    region = by_name["region"]
    check(region["distinct"] == 4, "region distinct=4")
    check(region["top_values"][0]["value"] == "North" and region["top_values"][0]["count"] == 4,
          "region top = North(4)")

    print("4) 布林欄（paid）")
    paid = by_name["paid"]
    check(paid["true"] == 5 and paid["false"] == 3, "paid true=5, false=3")

    print("5) 日期欄（created_date）")
    cd = by_name["created_date"]
    check(cd["span_days"] == 6, "created_date span_days=6（01-01 ~ 01-07）")

    print("6) warnings")
    types = {(w["column"], w["type"]) for w in prof["warnings"]}
    check(("order_id", "unique_key") in types, "order_id 觸發 unique_key 警訊")

    print("\n全部通過 ✓")


if __name__ == "__main__":
    main()
