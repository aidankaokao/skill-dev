#!/usr/bin/env python3
"""data-transform 的最小 smoke test（可獨立執行）。

- 運算式求值（含缺值與 dotted 欄名）不需任何外部套件即可驗證。
- 完整管線與 window 需要 jsonschema（run_pipeline 會驗證 Canonical Dataset 契約）。

執行：
    python skills/data-transform/tests/run_smoke.py
"""
import json
import sys
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
REPO = SKILL.parents[1]
sys.path.insert(0, str(SKILL / "scripts"))
sys.path.insert(0, str(REPO / "core"))

import transform as tf  # noqa: E402


def check(condition, message):
    mark = "✓" if condition else "✗"
    print(f"  [{mark}] {message}")
    if not condition:
        raise SystemExit(f"smoke 失敗：{message}")


def main():
    print("1) 運算式求值")
    check(tf.eval_expr("amount * (1 - discount_pct)", {"amount": 1200, "discount_pct": 0.1}) == 1080.0,
          "算術 net = 1080")
    check(tf.eval_expr("amount * 2", {"amount": None}) is None, "缺值算術得 None")
    check(tf.eval_expr("customer.tier == 'gold'", {"customer.tier": "gold"}) is True,
          "dotted 欄名比較（customer.tier）")
    check(tf.eval_expr("'高' if amount >= 1000 else '低'", {"amount": 1200}) == "高", "三元運算")
    check(tf.eval_expr("coalesce(amount, 0)", {"amount": None}) == 0, "coalesce 缺值回退")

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
    spec = {
        "spec_version": "1.0", "kind": "transform",
        "pipeline": [
            {"op": "derive", "column": "net", "expr": "amount * (1 - discount_pct)", "semantic": "currency"},
            {"op": "filter", "where": "net > 600"},
            {"op": "aggregate", "group_by": ["region"],
             "aggregations": [{"column": "net", "func": "sum", "as": "net_total"},
                              {"func": "count", "as": "orders"}]},
            {"op": "sort", "by": [{"column": "net_total", "order": "desc"}]},
        ],
    }

    print("2) 完整管線：derive -> filter -> aggregate -> sort")
    try:
        result = tf.run_pipeline(dataset, spec, generated_at="2026-07-11T00:00:00")
    except RuntimeError as exc:  # 多半是缺 jsonschema
        print(f"     (略過管線測試：{exc})")
        print("\n運算式部分通過 ✓")
        return

    recs = result["records"]
    check(len(recs) == 4, f"聚合後 4 個區域：{len(recs)}")
    check([r["region"] for r in recs] == ["North", "West", "South", "East"],
          f"依 net_total 由大到小：{[r['region'] for r in recs]}")
    check([r["net_total"] for r in recs] == [4220.0, 1870.0, 800.0, 665.0],
          f"各區 net_total：{[r['net_total'] for r in recs]}")
    check(recs[0]["orders"] == 4, "North 訂單數 = 4（A007 被 filter 濾掉）")
    check(result["meta"]["rows"] == 4 and result["meta"].get("transformed") is True,
          "meta.rows=4 且標記 transformed")

    print("3) window：分組總額（sum 廣播，用於佔比）")
    wspec = {"spec_version": "1.0", "kind": "transform", "pipeline": [
        {"op": "window", "partition_by": ["region"], "function": "sum",
         "column": "amount", "as": "region_total"}]}
    wres = tf.run_pipeline(dataset, wspec, generated_at="2026-07-11T00:00:00")
    north = next(r for r in wres["records"] if r["order_id"] == "A001")
    check(north["region_total"] == 4750.0, f"North 分組總額 = 4750：{north['region_total']}")

    print("4) window：分組內排名（rank）")
    rspec = {"spec_version": "1.0", "kind": "transform", "pipeline": [
        {"op": "window", "partition_by": ["region"],
         "order_by": [{"column": "amount", "order": "desc"}],
         "function": "rank", "as": "rk"}]}
    rres = tf.run_pipeline(dataset, rspec, generated_at="2026-07-11T00:00:00")
    a003 = next(r for r in rres["records"] if r["order_id"] == "A003")
    check(a003["rk"] == 1, f"A003（North 最大額 1500）排名第一：{a003['rk']}")

    print("\n全部通過 ✓")


if __name__ == "__main__":
    main()
