#!/usr/bin/env python3
"""api-response-normalizer 的最小 smoke test（可獨立執行）。

驗證：巢狀封包 + mapping spec -> 正確的 Canonical Dataset（含攤平、改名、drop、overrides）。

執行：
    python skills/api-response-normalizer/tests/run_smoke.py
（需要 jsonschema：pip install jsonschema；skill_core 會自動被尋得）
"""
import json
import sys
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
REPO = SKILL.parents[1]
sys.path.insert(0, str(SKILL / "scripts"))
sys.path.insert(0, str(REPO / "core"))

import skill_core as sc  # noqa: E402
import normalize as nz  # noqa: E402


def check(condition, message):
    mark = "✓" if condition else "✗"
    print(f"  [{mark}] {message}")
    if not condition:
        raise SystemExit(f"smoke 失敗：{message}")


def main():
    raw = {
        "status": "ok",
        "paging": {"page": 1, "page_size": 20, "total": 3},
        "data": {"items": [
            {"id": "0007", "customer": {"name": "Alice", "tier": "gold"}, "amount": 1299.0,
             "created_at": "2026-01-05", "paid": True, "tags": ["vip", "repeat"]},
            {"id": "0008", "customer": {"name": "Bob", "tier": "silver"}, "amount": 899.5,
             "created_at": "2026-01-06", "paid": False, "tags": []},
            {"id": "0009", "customer": {"name": "Carol", "tier": "gold"}, "amount": None,
             "created_at": "2026-01-07", "paid": True, "tags": ["repeat"]},
        ]},
    }
    spec = {
        "spec_version": "1.0", "kind": "mapping", "record_path": "data.items", "flatten": True,
        "rename": {"customer.name": "customer_name", "customer.tier": "customer_tier",
                   "created_at": "created_date"},
        "drop": ["tags"],
        "overrides": {"id": {"dtype": "text", "semantic": "id"},
                      "customer_tier": {"semantic": "category"}},
        "source": "api:orders",
    }

    print("1) mapping spec 驗證")
    sc.validate(spec, sc.load_schema(SKILL / "references" / "mapping-spec.schema.json"),
                label="mapping spec")
    check(True, "sample_mapping.json 通過 schema 驗證")

    print("2) 正規化 -> Canonical Dataset")
    ds = nz.normalize(raw, spec, generated_at="2026-07-11T00:00:00")
    for col in ds["schema"]:
        print(f"     {col}")
    by_name = {c["name"]: c for c in ds["schema"]}
    names = list(by_name)

    check(ds["meta"]["rows"] == 3, "rows == 3")
    check(ds["meta"]["source"] == "api:orders", "meta.source == api:orders")
    check(names == ["id", "customer_name", "customer_tier", "amount", "created_date", "paid"],
          f"欄位與順序正確（攤平+改名+drop）：{names}")
    # 巢狀 customer.* 被攤平並改名
    check("customer_name" in by_name and "customer_tier" in by_name, "巢狀 customer 已攤平改名")
    # tags（陣列欄）被 drop
    check("tags" not in by_name, "tags 已被 drop")
    # overrides：帶前導零 id 保成 text + id
    check(by_name["id"]["dtype"] == "text", "id override dtype=text（保住前導零）")
    check(by_name["id"]["semantic"] == "id", "id override semantic=id")
    check(by_name["customer_tier"]["semantic"] == "category", "customer_tier override semantic=category")
    # 自動推斷
    check(by_name["amount"]["dtype"] == "number", "amount dtype=number")
    check(by_name["amount"]["semantic"] == "currency", "amount semantic=currency")
    check(by_name["amount"]["nullable"] is True, "amount nullable=True（第三筆為 null）")
    check(by_name["created_date"]["dtype"] == "datetime", "created_date dtype=datetime")
    check(by_name["created_date"]["semantic"] == "date", "created_date semantic=date")
    check(by_name["paid"]["dtype"] == "bool", "paid dtype=bool")

    print("3) 輸出符合 Canonical Dataset 契約")
    sc.validate_dataset(ds)
    check(True, "validate_dataset 通過")

    print("\n全部通過 ✓")


if __name__ == "__main__":
    main()
