#!/usr/bin/env python3
"""把原始 API/DB 回傳 + mapping spec 正規化成 Canonical Dataset。

用法:
    python normalize.py <原始回傳.json> --spec <mapping.json> [--out out.json] [--generated-at <ISO>]

省略 --out 則印到 stdout。
"""
import argparse
import json
import sys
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

HERE = Path(__file__).resolve().parent
SPEC_SCHEMA = HERE.parent / "references" / "mapping-spec.schema.json"


def get_by_path(data, path):
    """依 dot 路徑走訪物件，取出目標（通常是記錄陣列）。"""
    if path in ("", "$", "."):
        return data
    cur = data
    for part in path.split("."):
        if not isinstance(cur, dict) or part not in cur:
            raise KeyError(f"record_path 無法解析：在 '{part}' 處中斷（path={path!r}）")
        cur = cur[part]
    return cur


def flatten_record(record, sep="."):
    """把巢狀物件攤平成 dotted 欄位；巢狀陣列原樣保留為值。非物件則包成 {'value': ...}。"""
    if not isinstance(record, dict):
        return {"value": record}
    out = {}

    def _rec(obj, prefix):
        for key, value in obj.items():
            full = f"{prefix}{sep}{key}" if prefix else str(key)
            if isinstance(value, dict):
                _rec(value, full)
            else:
                out[full] = value

    _rec(record, "")
    return out


def apply_overrides(dataset, overrides):
    """依 spec.overrides 覆寫欄位的 dtype / semantic。"""
    by_name = {col["name"]: col for col in dataset["schema"]}
    for name, override in overrides.items():
        col = by_name.get(name)
        if col is None:
            print(f"[warn] overrides 指定的欄位不存在：{name}", file=sys.stderr)
            continue
        if "dtype" in override:
            col["dtype"] = override["dtype"]
        if "semantic" in override:
            col["semantic"] = override["semantic"]
    return dataset


def _column_union(rows):
    """所有列的欄位聯集，保留首次出現順序。"""
    cols = []
    for row in rows:
        for key in row:
            if key not in cols:
                cols.append(key)
    return cols


def normalize(raw, spec, generated_at=None):
    """核心：raw + mapping spec -> Canonical Dataset。假設 spec 已通過 schema 驗證。"""
    sep = spec.get("flatten_separator", ".")
    do_flatten = spec.get("flatten", True)

    records_raw = get_by_path(raw, spec["record_path"])
    if isinstance(records_raw, dict):
        records_raw = [records_raw]
    if not isinstance(records_raw, list):
        raise TypeError(
            f"record_path 指到的不是陣列或物件：{type(records_raw).__name__}"
        )

    rename = spec.get("rename", {})
    select = spec.get("select")
    drop = list(spec.get("drop", []))

    # 1) 攤平
    rows = [
        flatten_record(item, sep) if do_flatten
        else (item if isinstance(item, dict) else {"value": item})
        for item in records_raw
    ]

    # 2) rename 的來源欄位必須存在（攤平後的名稱）——不存在就大聲報錯，別默默略過
    flat_cols = _column_union(rows)
    unknown = [k for k in rename if k not in flat_cols]
    if unknown:
        raise ValueError(
            "rename 參照了不存在的欄位：" + ", ".join(unknown)
            + "。攤平後可用的欄位：" + ", ".join(flat_cols)
        )
    if rename:
        rows = [{rename.get(k, k): v for k, v in row.items()} for row in rows]

    # 3) select / drop 的欄位必須存在（改名後的名稱）——select 不存在就報錯，別默默回填 null
    avail = _column_union(rows)
    if select is not None:
        unknown = [k for k in select if k not in avail]
        if unknown:
            raise ValueError(
                "select 參照了不存在的欄位：" + ", ".join(unknown)
                + "。可用欄位：" + ", ".join(avail)
                + "（提示：flatten 會把巢狀物件變成 dotted 欄位，例如 customer.name；"
                "select 要用攤平後的名稱。若只是想保留全部欄位，直接省略 select。）"
            )
        rows = [{k: row.get(k) for k in select} for row in rows]
    unknown_drop = [k for k in drop if k not in avail]
    if unknown_drop:
        print(f"[warn] drop 參照了不存在的欄位（已忽略）：{', '.join(unknown_drop)}", file=sys.stderr)
    if drop:
        drop_set = set(drop)
        rows = [{k: v for k, v in row.items() if k not in drop_set} for row in rows]

    dataset = sc.make_dataset(rows, source=spec.get("source"), generated_at=generated_at)
    if spec.get("overrides"):
        apply_overrides(dataset, spec["overrides"])
    sc.validate_dataset(dataset)
    return dataset


def main():
    ap = argparse.ArgumentParser(description="API/DB 回傳 -> Canonical Dataset")
    ap.add_argument("raw", help="原始回傳 JSON 檔")
    ap.add_argument("--spec", required=True, help="mapping spec JSON 檔")
    ap.add_argument("--out", help="輸出檔（省略則印到 stdout）")
    ap.add_argument("--generated-at", help="meta.generated_at 時間戳（省略則用現在時間）")
    args = ap.parse_args()

    for _f, _label in ((args.raw, "原始回傳"), (args.spec, "mapping spec")):
        if not Path(_f).is_file():
            print(f"[錯誤] 找不到{_label}檔案：{_f}", file=sys.stderr)
            sys.exit(1)
    try:
        raw = json.loads(Path(args.raw).read_text(encoding="utf-8"))
        spec = json.loads(Path(args.spec).read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        print(f"[錯誤] JSON 解析失敗：{exc}", file=sys.stderr)
        sys.exit(1)

    try:
        sc.validate(spec, sc.load_schema(SPEC_SCHEMA), label="mapping spec")
        dataset = normalize(raw, spec, generated_at=args.generated_at)
    except (sc.SpecValidationError, ValueError, KeyError, TypeError) as exc:
        print(f"[錯誤] {exc}", file=sys.stderr)
        sys.exit(1)

    if args.out:
        sc.save(dataset, args.out)
        print(f"已寫出 {args.out}（{dataset['meta']['rows']} 筆、{len(dataset['schema'])} 欄）")
    else:
        print(json.dumps(dataset, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
