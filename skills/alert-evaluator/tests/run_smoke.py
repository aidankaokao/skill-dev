#!/usr/bin/env python3
"""alert-evaluator 的最小 smoke test（可獨立執行）。

執行：
    python skills/alert-evaluator/tests/run_smoke.py
（需要 jsonschema：evaluate 會驗證 Canonical Dataset 契約）
"""
import json
import sys
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
REPO = SKILL.parents[1]
sys.path.insert(0, str(SKILL / "scripts"))
sys.path.insert(0, str(REPO / "core"))

import evaluate_alerts as ev  # noqa: E402


def check(condition, message):
    mark = "✓" if condition else "✗"
    print(f"  [{mark}] {message}")
    if not condition:
        raise SystemExit(f"smoke 失敗：{message}")


def main():
    dataset = {
        "records": [
            {"order_id": "A001", "region": "North", "amount": 1200, "created_date": "2026-01-01", "paid": True},
            {"order_id": "A002", "region": "South", "amount": 800, "created_date": "2026-01-02", "paid": False},
            {"order_id": "A003", "region": "North", "amount": 1500, "created_date": "2026-01-02", "paid": True},
            {"order_id": "A004", "region": "East", "amount": 700, "created_date": "2026-01-03", "paid": True},
            {"order_id": "A005", "region": "North", "amount": 950, "created_date": "2026-01-04", "paid": False},
            {"order_id": "A006", "region": "West", "amount": 2200, "created_date": "2026-01-05", "paid": True},
            {"order_id": "A007", "region": "South", "amount": 500, "created_date": "2026-01-06", "paid": False},
            {"order_id": "A008", "region": "North", "amount": 2600, "created_date": "2026-01-07", "paid": True},
        ],
        "schema": [
            {"name": "order_id", "dtype": "text", "semantic": "id", "nullable": False},
            {"name": "region", "dtype": "text", "semantic": "category", "nullable": False},
            {"name": "amount", "dtype": "number", "semantic": "currency", "nullable": False},
            {"name": "created_date", "dtype": "datetime", "semantic": "date", "nullable": False},
            {"name": "paid", "dtype": "bool", "semantic": "boolean", "nullable": False},
        ],
        "meta": {"source": "fixture", "rows": 8, "generated_at": "2026-07-11T00:00:00"},
    }
    spec = {
        "spec_version": "1.0", "kind": "alert",
        "rules": [
            {"id": "high_amount", "severity": "warning", "scope": "row",
             "when": "amount > 2000", "message": "金額異常：{order_id}（{region}）= {amount}"},
            {"id": "too_many_unpaid", "severity": "critical", "scope": "aggregate",
             "count_where": "paid == False", "op": ">", "threshold": 2,
             "message": "未付款訂單數 {value} 超過門檻 {threshold}"},
        ],
    }

    print("1) 評估告警")
    try:
        report = ev.evaluate(dataset, spec)
    except RuntimeError as exc:  # 多半是缺 jsonschema
        print(f"     (略過：{exc}） -> 改測純函式")
        check(ev._render("值={value}", {"value": 3}) == "值=3", "訊息模板渲染")
        print("\n純函式部分通過 ✓")
        return

    s = report["summary"]
    check(s["total"] == 3, f"共 3 則告警：{s['total']}")
    check(s["by_severity"] == {"info": 0, "warning": 2, "critical": 1},
          f"分級計數正確：{s['by_severity']}")
    check(s["rules_evaluated"] == 2, "評估了 2 條規則")

    print("2) row 告警（amount > 2000）")
    row_alerts = [a for a in report["alerts"] if a["scope"] == "row"]
    idxs = sorted(a["row_index"] for a in row_alerts)
    check(idxs == [5, 7], f"命中 A006(5) 與 A008(7)：{idxs}")
    check("A006" in row_alerts[0]["message"] or "A008" in row_alerts[0]["message"],
          "訊息含 order_id")

    print("3) aggregate 告警（未付款數 > 2）")
    agg = [a for a in report["alerts"] if a["scope"] == "aggregate"][0]
    check(agg["value"] == 3 and agg["severity"] == "critical", f"未付款數=3、critical：{agg['value']}")
    check("3" in agg["message"] and "2" in agg["message"], "訊息填入 value 與 threshold")

    print("\n全部通過 ✓")


if __name__ == "__main__":
    main()
