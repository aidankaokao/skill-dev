#!/usr/bin/env python3
"""依告警規則（rule spec）評估一個 Canonical Dataset，輸出結構化告警清單。

用法:
    python evaluate_alerts.py <canonical_dataset.json> --spec <rules.json> [--out out.json]

規則有兩種 scope：
- row：對每一列評估 when 條件，命中就產生一則告警。
- aggregate：對整個資料集算一個指標，與門檻比較，成立就產生一則告警。
"""
import argparse
import json
import re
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
SPEC_SCHEMA = HERE.parent / "references" / "alert-spec.schema.json"

_SEVERITIES = ("info", "warning", "critical")
_CMP = {
    ">": lambda a, b: a > b, ">=": lambda a, b: a >= b,
    "<": lambda a, b: a < b, "<=": lambda a, b: a <= b,
    "==": lambda a, b: a == b, "!=": lambda a, b: a != b,
}
_TOKEN = re.compile(r"\{([^{}]+)\}")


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


def _render(template, mapping):
    """把 {欄名} 佔位符換成 mapping 的值（支援 dotted 欄名）。"""
    if not template:
        return ""
    return _TOKEN.sub(lambda m: str(mapping.get(m.group(1), m.group(0))), template)


def _metric_value(records, rule):
    """計算 aggregate 規則的指標值。支援 metric(func/column) 或 count_where(expr)。"""
    if "count_where" in rule:
        return sum(1 for r in records if sc.truthy(sc.eval_expr(rule["count_where"], r)))

    metric = rule.get("metric")
    if not metric or "func" not in metric:
        raise ValueError("aggregate 規則需要 metric{func[,column]} 或 count_where")
    func = metric["func"]
    if func == "count":
        return len(records)
    col = metric.get("column")
    if not col:
        raise ValueError(f"metric func={func} 需要 column")
    nums = [x for x in (_to_number(r.get(col)) for r in records) if x is not None]
    if not nums:
        return None
    funcs = {
        "sum": sum, "mean": lambda v: sum(v) / len(v),
        "min": min, "max": max, "median": statistics.median,
    }
    if func not in funcs:
        raise ValueError(f"未知的 metric func：{func}")
    return funcs[func](nums)


def evaluate(dataset, spec):
    sc.validate_dataset(dataset)
    records = dataset["records"]
    colnames = {c["name"] for c in dataset["schema"]}
    alerts = []

    for idx, rule in enumerate(spec["rules"]):
        severity = rule.get("severity")
        if severity not in _SEVERITIES:
            raise ValueError(f"rules[{idx}] severity 必須是 {_SEVERITIES} 之一")
        scope = rule.get("scope", "row")

        if scope == "row":
            if "when" not in rule:
                raise ValueError(f"rules[{idx}] row 規則需要 when")
            for row_index, record in enumerate(records):
                if sc.truthy(sc.eval_expr(rule["when"], record)):
                    alerts.append({
                        "rule_id": rule.get("id"),
                        "severity": severity,
                        "scope": "row",
                        "row_index": row_index,
                        "message": _render(rule.get("message", ""), record),
                        "row": record,
                    })
        elif scope == "aggregate":
            if "op" not in rule or "threshold" not in rule:
                raise ValueError(f"rules[{idx}] aggregate 規則需要 op 與 threshold")
            cmp = _CMP.get(rule["op"])
            if cmp is None:
                raise ValueError(f"rules[{idx}] 未知的比較運算子：{rule['op']}")
            value = _metric_value(records, rule)
            if value is not None and cmp(value, rule["threshold"]):
                alerts.append({
                    "rule_id": rule.get("id"),
                    "severity": severity,
                    "scope": "aggregate",
                    "value": value,
                    "message": _render(rule.get("message", ""),
                                       {"value": value, "threshold": rule["threshold"]}),
                })
        else:
            raise ValueError(f"rules[{idx}] 未知的 scope：{scope}")

    by_severity = {s: sum(1 for a in alerts if a["severity"] == s) for s in _SEVERITIES}
    return {
        "meta": dataset.get("meta", {}),
        "summary": {
            "total": len(alerts),
            "by_severity": by_severity,
            "rules_evaluated": len(spec["rules"]),
        },
        "alerts": alerts,
    }


def main():
    ap = argparse.ArgumentParser(description="Canonical Dataset + rule spec -> 告警清單")
    ap.add_argument("dataset", help="Canonical Dataset JSON 檔")
    ap.add_argument("--spec", required=True, help="rule spec JSON 檔")
    ap.add_argument("--out", help="輸出檔（省略則印到 stdout）")
    args = ap.parse_args()

    for f, label in ((args.dataset, "資料集"), (args.spec, "rule spec")):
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
        sc.validate(spec, sc.load_schema(SPEC_SCHEMA), label="rule spec")
        report = evaluate(dataset, spec)
    except (sc.SpecValidationError, ValueError, KeyError, TypeError) as exc:
        print(f"[錯誤] {exc}", file=sys.stderr)
        sys.exit(1)

    if args.out:
        Path(args.out).write_text(
            json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        s = report["summary"]
        print(f"已寫出 {args.out}（{s['total']} 則告警："
              f"critical {s['by_severity']['critical']}、"
              f"warning {s['by_severity']['warning']}、info {s['by_severity']['info']}）")
    else:
        print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
