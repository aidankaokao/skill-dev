#!/usr/bin/env python3
"""對一個 Canonical Dataset 產生統計剖析（profile），輸出 JSON。

用法:
    python profile.py <canonical_dataset.json> [--top N] [--out out.json]

輸出包含：整體規模與完整度、每欄的型別/缺漏/分布統計、以及資料品質警訊（warnings）。
只依賴標準函式庫；輸入會先用 skill_core 驗證是否符合 Canonical Dataset 契約。
"""
import argparse
import json
import statistics
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

# 讓 skill_core 可被 import：已安裝則直接用；否則於 repo 內往上尋找 core/
try:
    import skill_core as sc
except ImportError:
    for _parent in Path(__file__).resolve().parents:
        _core = _parent / "core"
        if (_core / "skill_core" / "__init__.py").exists():
            sys.path.insert(0, str(_core))
            break
    import skill_core as sc

_DT_FORMATS = (
    "%Y-%m-%d", "%Y/%m/%d", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S",
    "%Y/%m/%d %H:%M:%S", "%Y%m%d",
)


def _is_empty(value):
    return value is None or (isinstance(value, str) and value.strip() == "")


def _to_number(value):
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        try:
            return float(value.strip().replace(",", ""))
        except ValueError:
            return None
    return None


def _to_datetime(value):
    if not isinstance(value, str):
        return None
    s = value.strip()
    for fmt in _DT_FORMATS:
        try:
            return datetime.strptime(s, fmt)
        except ValueError:
            continue
    return None


def _to_bool(value):
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        low = value.strip().lower()
        if low in ("true", "yes"):
            return True
        if low in ("false", "no"):
            return False
    return None


def _key(value):
    """把值轉成可雜湊、可比較的鍵（供 distinct / top 計數；list/dict 轉成 JSON 字串）。"""
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def profile_column(col, values, top_n):
    dtype = col["dtype"]
    n = len(values)
    non_missing = [v for v in values if not _is_empty(v)]
    missing = n - len(non_missing)
    keys = [_key(v) for v in non_missing]

    out = {
        "name": col["name"],
        "dtype": dtype,
        "semantic": col.get("semantic"),
        "nullable": col.get("nullable", missing > 0),
        "count": len(non_missing),
        "missing": missing,
        "missing_pct": round(missing / n * 100, 2) if n else 0.0,
        "distinct": len(set(keys)),
    }

    if dtype == "number":
        nums = [x for x in (_to_number(v) for v in non_missing) if x is not None]
        if nums:
            out["min"] = min(nums)
            out["max"] = max(nums)
            out["mean"] = round(statistics.mean(nums), 4)
            out["median"] = round(statistics.median(nums), 4)
            out["std"] = round(statistics.pstdev(nums), 4) if len(nums) >= 2 else 0.0
            out["zeros"] = sum(1 for x in nums if x == 0)
            out["negatives"] = sum(1 for x in nums if x < 0)
            if len(nums) >= 2 and out["std"] > 0:
                lo = out["mean"] - 3 * out["std"]
                hi = out["mean"] + 3 * out["std"]
                out["outliers_3sigma"] = sum(1 for x in nums if x < lo or x > hi)
    elif dtype == "datetime":
        dts = [d for d in (_to_datetime(v) for v in non_missing) if d is not None]
        if dts:
            out["min"] = min(dts).isoformat()
            out["max"] = max(dts).isoformat()
            out["span_days"] = (max(dts) - min(dts)).days
    elif dtype == "bool":
        bools = [_to_bool(v) for v in non_missing]
        out["true"] = sum(1 for b in bools if b is True)
        out["false"] = sum(1 for b in bools if b is False)
    else:  # text
        if non_missing:
            counter = Counter(keys)
            out["top_values"] = [
                {"value": k, "count": c, "pct": round(c / len(non_missing) * 100, 2)}
                for k, c in counter.most_common(top_n)
            ]
            lengths = [len(v) for v in non_missing if isinstance(v, str)]
            if lengths:
                out["max_length"] = max(lengths)
        else:
            out["top_values"] = []
    return out


def build_warnings(columns, rows):
    warnings = []
    for c in columns:
        name = c["name"]
        if c["missing_pct"] >= 50:
            warnings.append({"level": "warn", "column": name, "type": "high_missing",
                             "message": f"缺漏率 {c['missing_pct']}%，下游使用前需先處理缺值"})
        if c["count"] > 0 and c["distinct"] == 1:
            warnings.append({"level": "info", "column": name, "type": "constant",
                             "message": "單一值（常數欄），對分析/畫圖通常無資訊量"})
        if rows > 1 and c["count"] == rows and c["distinct"] == rows:
            warnings.append({"level": "info", "column": name, "type": "unique_key",
                             "message": "每列皆唯一，疑似識別碼/主鍵，不適合當分組維度或數值分析"})
        if c.get("semantic") == "id" and c["dtype"] == "number":
            warnings.append({"level": "warn", "column": name, "type": "id_as_number",
                             "message": "語意為 id 但型別為 number，可能掉前導零；建議正規化時 override 成 text"})
        if (c["dtype"] == "text" and c["count"] > 20
                and c["distinct"] / c["count"] > 0.9 and c["distinct"] < rows):
            warnings.append({"level": "info", "column": name, "type": "high_cardinality",
                             "message": "高基數文字欄，不適合直接當類別維度畫圖"})
        if c.get("outliers_3sigma", 0) > 0:
            warnings.append({"level": "info", "column": name, "type": "outliers",
                             "message": f"{c['outliers_3sigma']} 個值超出 3σ，可能是離群值或資料錯誤"})
    return warnings


def build_profile(dataset, top_n=5):
    sc.validate_dataset(dataset)  # 先確認輸入符合 Canonical Dataset 契約
    records = dataset["records"]
    schema = dataset["schema"]
    rows = len(records)

    columns = []
    missing_cells = 0
    for col in schema:
        values = [r.get(col["name"]) for r in records]
        cprofile = profile_column(col, values, top_n)
        columns.append(cprofile)
        missing_cells += cprofile["missing"]

    total_cells = rows * len(schema)

    seen = set()
    duplicate_rows = 0
    for record in records:
        rowkey = json.dumps(
            {col["name"]: _key(record.get(col["name"])) for col in schema},
            ensure_ascii=False, sort_keys=True,
        )
        if rowkey in seen:
            duplicate_rows += 1
        else:
            seen.add(rowkey)

    return {
        "meta": dataset.get("meta", {}),
        "shape": {"rows": rows, "columns": len(schema)},
        "completeness": {
            "total_cells": total_cells,
            "missing_cells": missing_cells,
            "missing_pct": round(missing_cells / total_cells * 100, 2) if total_cells else 0.0,
        },
        "duplicate_rows": duplicate_rows,
        "columns": columns,
        "warnings": build_warnings(columns, rows),
    }


def main():
    ap = argparse.ArgumentParser(description="Canonical Dataset -> 統計剖析（profile）")
    ap.add_argument("dataset", help="Canonical Dataset JSON 檔")
    ap.add_argument("--top", type=int, default=5, help="類別欄位顯示的 top 值數量")
    ap.add_argument("--out", help="輸出檔（省略則印到 stdout）")
    args = ap.parse_args()

    path = Path(args.dataset)
    if not path.is_file():
        print(f"[錯誤] 找不到檔案：{args.dataset}"
              "（提示：跨 skill 傳檔請用共用工作區的絕對路徑，別用裸相對路徑）", file=sys.stderr)
        sys.exit(1)
    try:
        dataset = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        print(f"[錯誤] JSON 解析失敗：{exc}", file=sys.stderr)
        sys.exit(1)
    try:
        profile = build_profile(dataset, top_n=args.top)
    except (sc.SpecValidationError, ValueError, KeyError, TypeError) as exc:
        print(f"[錯誤] {exc}", file=sys.stderr)
        sys.exit(1)

    if args.out:
        Path(args.out).write_text(
            json.dumps(profile, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(f"已寫出 {args.out}（{profile['shape']['rows']} 筆、{profile['shape']['columns']} 欄，"
              f"{len(profile['warnings'])} 則警訊）")
    else:
        print(json.dumps(profile, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
