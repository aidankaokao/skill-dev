#!/usr/bin/env python3
"""對 Canonical Dataset 套用宣告式 transform spec（op 管線），確定性執行。

用法:
    python transform.py <canonical_dataset.json> --spec <transform.json> [--out out.json] [--generated-at <ISO>]

支援的 op：filter / select / drop / rename / derive / aggregate / sort / limit / window。
輸入與輸出都是 Canonical Dataset；spec 執行前會驗證。
"""
import argparse
import json
import statistics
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
SPEC_SCHEMA = HERE.parent / "references" / "transform-spec.schema.json"

# 安全運算式求值器由 skill_core 共用（filter 的 where、derive 的 expr）
eval_expr = sc.eval_expr


# --------------------------------------------------------------------------- #
# 值的小工具
# --------------------------------------------------------------------------- #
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


def _key(value):
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def _sortkey(v):
    n = _to_number(v)
    if n is not None:
        return (0, n)
    return (1, str(v)) if v is not None else (2, "")


def _truthy(v):
    return v is not None and bool(v)


# --------------------------------------------------------------------------- #
# schema 維護
# --------------------------------------------------------------------------- #
def _schema_map(schema):
    return {c["name"]: c for c in schema}


def _order(schema):
    return [c["name"] for c in schema]


def _col_meta(name, values, semantic=None):
    dtype = sc.infer_dtype(values)
    return {
        "name": name,
        "dtype": dtype,
        "semantic": semantic if semantic is not None else sc.infer_semantic(name, dtype),
        "nullable": any(_is_empty(v) for v in values),
    }


def _require_columns(table, cols, opname):
    avail = {c["name"] for c in table["schema"]}
    missing = [c for c in cols if c not in avail]
    if missing:
        raise ValueError(
            f"{opname} 參照了不存在的欄位：{', '.join(missing)}。"
            f"可用欄位：{', '.join(_order(table['schema']))}"
        )


# --------------------------------------------------------------------------- #
# ops
# --------------------------------------------------------------------------- #
def op_filter(table, step):
    where = step.get("where")
    if not isinstance(where, str):
        raise ValueError('filter 需要 where（字串運算式，例："amount > 1000"）')
    records = [r for r in table["records"] if _truthy(eval_expr(where, r))]
    return {"records": records, "schema": table["schema"]}


def op_select(table, step):
    cols = step.get("columns")
    if not isinstance(cols, list) or not cols or not all(isinstance(c, str) for c in cols):
        raise ValueError("select 需要 columns（非空的欄位名字串陣列）")
    _require_columns(table, cols, "select")
    smap = _schema_map(table["schema"])
    records = [{c: r.get(c) for c in cols} for r in table["records"]]
    return {"records": records, "schema": [smap[c] for c in cols]}


def op_drop(table, step):
    raw_cols = step.get("columns")
    if not isinstance(raw_cols, list) or not raw_cols or not all(isinstance(c, str) for c in raw_cols):
        raise ValueError("drop 需要 columns（非空的欄位名字串陣列）")
    cols = set(raw_cols)
    records = [{k: v for k, v in r.items() if k not in cols} for r in table["records"]]
    schema = [c for c in table["schema"] if c["name"] not in cols]
    return {"records": records, "schema": schema}


def op_rename(table, step):
    mapping = step.get("rename")
    if not isinstance(mapping, dict) or not mapping:
        raise ValueError('rename 需要 rename 對照物件（例：{"amount":"sales"}）')
    _require_columns(table, list(mapping), "rename")
    records = [{mapping.get(k, k): v for k, v in r.items()} for r in table["records"]]
    schema = [{**c, "name": mapping.get(c["name"], c["name"])} for c in table["schema"]]
    return {"records": records, "schema": schema}


def op_derive(table, step):
    name, expr = step.get("column"), step.get("expr")
    if not isinstance(name, str) or not isinstance(expr, str):
        raise ValueError('derive 需要 column（字串）與 expr（字串運算式，例："revenue - cost"）')
    records, values = [], []
    for r in table["records"]:
        value = eval_expr(expr, r)
        new_row = dict(r)
        new_row[name] = value
        records.append(new_row)
        values.append(value)
    schema = [c for c in table["schema"] if c["name"] != name]
    schema.append(_col_meta(name, values, step.get("semantic")))
    return {"records": records, "schema": schema}


def _agg(rows, spec):
    func, col = spec["func"], spec.get("column")
    if func == "count":
        return len(rows)
    vals = [r.get(col) for r in rows]
    nums = [x for x in (_to_number(v) for v in vals) if x is not None]
    if func == "sum":
        return sum(nums) if nums else 0
    if func == "mean":
        return sum(nums) / len(nums) if nums else None
    if func == "min":
        return min(nums) if nums else None
    if func == "max":
        return max(nums) if nums else None
    if func == "median":
        return statistics.median(nums) if nums else None
    if func == "nunique":
        return len({_key(v) for v in vals if not _is_empty(v)})
    if func == "first":
        return vals[0] if vals else None
    if func == "last":
        return vals[-1] if vals else None
    raise ValueError(f"未知的聚合函式：{func}")


def op_aggregate(table, step):
    aggs = step.get("aggregations")
    if not isinstance(aggs, list) or not aggs:
        raise ValueError('aggregate 需要 aggregations（非空「陣列」，每項為物件；'
                         '例：[{"column":"amount","func":"sum","as":"amount_total"}]）')
    group_by = step.get("group_by", [])
    if not isinstance(group_by, list):
        raise ValueError("aggregate 的 group_by 必須是欄位名陣列（可為空陣列＝全表一組）")
    _require_columns(table, group_by, "aggregate")
    for a in aggs:
        if not isinstance(a, dict):
            raise ValueError('每個 aggregation 必須是物件，例：{"column":"amount","func":"sum","as":"amount_total"}')
        if "func" not in a or "as" not in a:
            raise ValueError("每個 aggregation 需要 func 與 as")
        if a["func"] != "count":
            if "column" not in a:
                raise ValueError(f"aggregation {a['as']}（func={a['func']}）需要 column")
            _require_columns(table, [a["column"]], "aggregate")

    groups, order = {}, []
    for r in table["records"]:
        key = tuple(_key(r.get(g)) for g in group_by)
        if key not in groups:
            groups[key] = []
            order.append(key)
        groups[key].append(r)

    records = []
    for key in order:
        rows = groups[key]
        rec = {g: rows[0].get(g) for g in group_by}
        for a in aggs:
            rec[a["as"]] = _agg(rows, a)
        records.append(rec)

    smap = _schema_map(table["schema"])
    schema = [smap[g] for g in group_by]
    for a in aggs:
        schema.append(_col_meta(a["as"], [rec.get(a["as"]) for rec in records], a.get("semantic")))
    return {"records": records, "schema": schema}


def op_sort(table, step):
    by = step.get("by")
    if not isinstance(by, list) or not by or not all(isinstance(b, dict) and "column" in b for b in by):
        raise ValueError('sort 需要 by（例：[{"column":"amount","order":"desc"}]）')
    _require_columns(table, [b["column"] for b in by], "sort")
    records = list(table["records"])
    for b in reversed(by):
        col = b["column"]
        records.sort(key=lambda r: _sortkey(r.get(col)), reverse=(b.get("order", "asc") == "desc"))
    return {"records": records, "schema": table["schema"]}


def op_limit(table, step):
    n = step.get("n")
    if not isinstance(n, int) or n < 0:
        raise ValueError("limit 需要非負整數 n")
    return {"records": table["records"][:n], "schema": table["schema"]}


def op_window(table, step):
    func = step.get("function")
    asname = step.get("as")
    if not func or not asname:
        raise ValueError(
            "window 需要 function 與 as。function 可為："
            "row_number / rank / cumsum / sum / moving_avg / lag / pct_change；"
            "另可選 partition_by、order_by、column、window（moving_avg 視窗大小）、offset。"
            "範例（3 日移動平均）："
            '{"op":"window","order_by":[{"column":"day","order":"asc"}],'
            '"function":"moving_avg","column":"revenue","window":3,"as":"revenue_ma3"}'
        )
    part = step.get("partition_by", [])
    order_by = step.get("order_by", [])
    if not isinstance(part, list):
        raise ValueError("window 的 partition_by 必須是欄位名陣列")
    if not isinstance(order_by, list) or not all(isinstance(b, dict) and "column" in b for b in order_by):
        raise ValueError('window 的 order_by 必須是 [{"column":..,"order":..}] 陣列')
    col = step.get("column")
    size = step.get("window", 3)
    offset = step.get("offset", 1)
    _require_columns(table, part + [b["column"] for b in order_by], "window")
    if func in ("cumsum", "sum", "moving_avg", "pct_change") and not col:
        raise ValueError(f"window function={func} 需要 column")
    if col:
        _require_columns(table, [col], "window")

    records = table["records"]
    n = len(records)
    result = [None] * n

    partitions, porder = {}, []
    for i, r in enumerate(records):
        k = tuple(_key(r.get(g)) for g in part)
        if k not in partitions:
            partitions[k] = []
            porder.append(k)
        partitions[k].append(i)

    for k in porder:
        idxs = partitions[k]
        if order_by:
            idxs = list(idxs)
            for b in reversed(order_by):
                c = b["column"]
                idxs.sort(key=lambda i: _sortkey(records[i].get(c)),
                          reverse=(b.get("order", "asc") == "desc"))
        if func == "row_number":
            for pos, i in enumerate(idxs):
                result[i] = pos + 1
        elif func == "rank":
            keycol = order_by[0]["column"] if order_by else col
            prev, rank = object(), 0
            for pos, i in enumerate(idxs):
                val = _key(records[i].get(keycol))
                if val != prev:
                    rank = pos + 1
                    prev = val
                result[i] = rank
        elif func == "cumsum":
            run = 0.0
            for i in idxs:
                v = _to_number(records[i].get(col))
                if v is not None:
                    run += v
                result[i] = run
        elif func == "sum":
            total = sum(x for x in (_to_number(records[i].get(col)) for i in idxs) if x is not None)
            for i in idxs:
                result[i] = total
        elif func == "moving_avg":
            vals = [_to_number(records[i].get(col)) for i in idxs]
            for pos, i in enumerate(idxs):
                window_vals = [v for v in vals[max(0, pos - size + 1):pos + 1] if v is not None]
                result[i] = sum(window_vals) / len(window_vals) if window_vals else None
        elif func == "lag":
            vals = [records[i].get(col) if col else None for i in idxs]
            for pos, i in enumerate(idxs):
                j = pos - offset
                result[i] = vals[j] if j >= 0 else None
        elif func == "pct_change":
            vals = [_to_number(records[i].get(col)) for i in idxs]
            for pos, i in enumerate(idxs):
                prev = vals[pos - offset] if pos - offset >= 0 else None
                cur = vals[pos]
                result[i] = (cur - prev) / prev if (prev not in (None, 0) and cur is not None) else None
        else:
            raise ValueError(
                f"未知的 window function：{func}"
                "（可用：row_number/rank/cumsum/sum/moving_avg/lag/pct_change）")

    new_records = []
    for i, r in enumerate(records):
        nr = dict(r)
        nr[asname] = result[i]
        new_records.append(nr)
    schema = [c for c in table["schema"] if c["name"] != asname]
    schema.append(_col_meta(asname, result, step.get("semantic")))
    return {"records": new_records, "schema": schema}


OPS = {
    "filter": op_filter, "select": op_select, "drop": op_drop, "rename": op_rename,
    "derive": op_derive, "aggregate": op_aggregate, "sort": op_sort,
    "limit": op_limit, "window": op_window,
}


# --------------------------------------------------------------------------- #
# 主流程
# --------------------------------------------------------------------------- #
def _finalize_schema(table):
    out = []
    for c in table["schema"]:
        name = c["name"]
        nullable = any((name not in r) or _is_empty(r.get(name)) for r in table["records"])
        out.append({"name": name, "dtype": c["dtype"],
                    "semantic": c.get("semantic"), "nullable": nullable})
    return out


def run_pipeline(dataset, spec, generated_at=None):
    sc.validate_dataset(dataset)
    table = {
        "records": [dict(r) for r in dataset["records"]],
        "schema": [dict(c) for c in dataset["schema"]],
    }
    for i, step in enumerate(spec["pipeline"]):
        op = step.get("op")
        fn = OPS.get(op)
        if fn is None:
            raise ValueError(f"pipeline[{i}] 未知的 op：{op}。支援：{', '.join(OPS)}")
        try:
            table = fn(table, step)
        except ValueError as exc:
            raise ValueError(f"pipeline[{i}] op={op}：{exc}")

    meta = dict(dataset.get("meta", {}))
    meta["rows"] = len(table["records"])
    if generated_at:
        meta["generated_at"] = generated_at
    meta["transformed"] = True

    result = {"records": table["records"], "schema": _finalize_schema(table), "meta": meta}
    sc.validate_dataset(result)
    return result


def main():
    ap = argparse.ArgumentParser(description="Canonical Dataset + transform spec -> Canonical Dataset")
    ap.add_argument("dataset", help="輸入 Canonical Dataset JSON 檔")
    ap.add_argument("--spec", required=True, help="transform spec JSON 檔")
    ap.add_argument("--out", help="輸出檔（省略則印到 stdout）")
    ap.add_argument("--generated-at", help="輸出 meta.generated_at 時間戳")
    args = ap.parse_args()

    for f, label in ((args.dataset, "資料集"), (args.spec, "transform spec")):
        if not Path(f).is_file():
            print(f"[錯誤] 找不到{label}檔案：{f}", file=sys.stderr)
            sys.exit(1)
    try:
        dataset = json.loads(Path(args.dataset).read_text(encoding="utf-8"))
        spec = json.loads(Path(args.spec).read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        print(f"[錯誤] JSON 解析失敗：{exc}", file=sys.stderr)
        sys.exit(1)

    try:
        sc.validate(spec, sc.load_schema(SPEC_SCHEMA), label="transform spec")
        result = run_pipeline(dataset, spec, generated_at=args.generated_at)
    except (sc.SpecValidationError, ValueError, KeyError, TypeError) as exc:
        print(f"[錯誤] {exc}", file=sys.stderr)
        sys.exit(1)

    if args.out:
        sc.save(result, args.out)
        print(f"已寫出 {args.out}（{result['meta']['rows']} 筆、{len(result['schema'])} 欄）")
    else:
        print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
