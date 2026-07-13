#!/usr/bin/env python3
"""skill_core 的最小 smoke test（可獨立執行，不需 pytest）。

驗證：
  1. 由 raw records 組出 Canonical Dataset，型別/語意推斷正確。
  2. Canonical Dataset 通過契約驗證。
  3. spec 驗證：合法 spec 通過、非法 spec 被擋下。

執行：
    python core/tests/run_smoke.py
（spec 驗證段落需要 jsonschema：pip install jsonschema）
"""
import json
import sys
from pathlib import Path

# 讓本檔可直接執行、無需先安裝 skill_core：把 core/ 加入 import 路徑
CORE_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CORE_DIR))

import skill_core as sc  # noqa: E402

FIXTURES = Path(__file__).parent / "fixtures"


def check(condition, message):
    mark = "✓" if condition else "✗"
    print(f"  [{mark}] {message}")
    if not condition:
        raise SystemExit(f"smoke 失敗：{message}")


def main():
    print("1) 由 raw records 組出 Canonical Dataset")
    records = json.loads((FIXTURES / "sample_records.json").read_text(encoding="utf-8"))
    ds = sc.make_dataset(
        records, source="fixture:sample_records", generated_at="2026-07-11T00:00:00"
    )
    by_name = {c["name"]: c for c in ds["schema"]}
    for col in ds["schema"]:
        print(f"     {col}")

    check(ds["meta"]["rows"] == 3, "meta.rows == 3")
    # order_id 是帶前導零的數字字串：dtype=number，但 semantic 應被名稱提示標為 id
    check(by_name["order_id"]["dtype"] == "number", "order_id dtype=number")
    check(by_name["order_id"]["semantic"] == "id", "order_id semantic=id（保住『別當數字』的意圖）")
    check(by_name["amount"]["dtype"] == "number", "amount dtype=number")
    check(by_name["amount"]["semantic"] == "currency", "amount semantic=currency")
    check(by_name["amount"]["nullable"] is True, "amount nullable=True（第三筆為空）")
    check(by_name["created_date"]["dtype"] == "datetime", "created_date dtype=datetime")
    check(by_name["created_date"]["semantic"] == "date", "created_date semantic=date")
    check(by_name["category"]["dtype"] == "text", "category dtype=text")
    check(by_name["category"]["semantic"] == "category", "category semantic=category")
    check(by_name["paid"]["dtype"] == "bool", "paid dtype=bool")

    print("1b) 安全運算式求值（skill_core.expr）")
    check(sc.eval_expr("amount * 2", {"amount": 5}) == 10, "算術求值")
    check(sc.eval_expr("amount * 2", {"amount": None}) is None, "缺值算術得 None")
    check(sc.eval_expr("customer.tier == 'gold'", {"customer.tier": "gold"}) is True, "dotted 欄名")

    print("2) Canonical Dataset 契約驗證")
    try:
        sc.validate_dataset(ds)
        check(True, "validate_dataset 通過")
    except RuntimeError as exc:
        print(f"     (略過：{exc})")
        print("\n提示：pip install jsonschema 後可執行契約與 spec 驗證段落。")
        return

    print("3) spec 驗證（合法 / 非法）")
    demo_schema = {
        "type": "object",
        "required": ["kind"],
        "properties": {"kind": {"const": "demo"}},
    }
    sc.validate({"kind": "demo"}, demo_schema, label="demo spec")
    check(True, "合法 spec 通過")
    try:
        sc.validate({"kind": "wrong"}, demo_schema, label="demo spec")
        check(False, "非法 spec 應被擋下")
    except sc.SpecValidationError:
        check(True, "非法 spec 如預期被擋下")

    print("\n全部通過 ✓")


if __name__ == "__main__":
    main()
