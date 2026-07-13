#!/usr/bin/env python3
"""從 Canonical Dataset + chart spec 畫一張圖（matplotlib 或 plotly 後端）。

用法:
    python render_chart.py <canonical_dataset.json> --spec <chart.json> [--out chart.png|chart.html]

matplotlib 後端輸出 PNG；plotly 後端輸出互動 HTML。省略 --out 時依後端自動命名。
"""
import argparse
import json
import math
import sys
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

HERE = Path(__file__).resolve().parent
SPEC_SCHEMA = HERE.parent / "references" / "chart-spec.schema.json"

_DT_FORMATS = ("%Y-%m-%d", "%Y/%m/%d", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S", "%Y%m%d")


# --------------------------------------------------------------------------- #
# 小工具
# --------------------------------------------------------------------------- #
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
    if s.endswith("Z"):  # ISO 8601 的 UTC 標記，如 2026-01-05T09:12:00Z
        s = s[:-1]
    for fmt in _DT_FORMATS:
        try:
            return datetime.strptime(s, fmt)
        except ValueError:
            continue
    return None


def _column(records, name):
    return [r.get(name) for r in records]


def _numeric(values):
    return [_to_number(v) for v in values]


def _unique_order(values):
    seen, order = set(), []
    for v in values:
        if v not in seen:
            seen.add(v)
            order.append(v)
    return order


def _aggregate(pairs, func):
    """pairs: list of (key, number|None) -> {key: aggregated}，保留鍵首次出現順序。"""
    groups = {}
    for key, value in pairs:
        groups.setdefault(key, []).append(value)
    out = {}
    for key, values in groups.items():
        nums = [v for v in values if v is not None]
        if func == "count":
            out[key] = len(values)
        elif not nums:
            out[key] = 0
        elif func == "sum":
            out[key] = sum(nums)
        elif func == "mean":
            out[key] = sum(nums) / len(nums)
        elif func == "min":
            out[key] = min(nums)
        elif func == "max":
            out[key] = max(nums)
    return out


def _sortkey(v):
    n = _to_number(v)
    if n is not None:
        return (0, n)
    d = _to_datetime(v) if isinstance(v, str) else None
    if d is not None:
        return (1, d.timestamp())
    return (2, str(v))


def _apply_sort_limit(x, series, spec):
    sort, limit = spec.get("sort"), spec.get("limit")
    order = list(range(len(x)))
    if sort == "x":
        order.sort(key=lambda i: _sortkey(x[i]))
    elif sort == "y" and series:
        order.sort(
            key=lambda i: (series[0]["y"][i] if series[0]["y"][i] is not None else float("-inf")),
            reverse=True,
        )
    x = [x[i] for i in order]
    series = [{"name": s["name"], "y": [s["y"][i] for i in order]} for s in series]
    if limit:
        x = x[:limit]
        series = [{"name": s["name"], "y": s["y"][:limit]} for s in series]
    return x, series


# --------------------------------------------------------------------------- #
# 檢查與資料準備
# --------------------------------------------------------------------------- #
def _check_columns(spec, colnames):
    refs = []
    for key in ("x", "series", "value", "status"):
        val = spec.get(key)
        if isinstance(val, str):
            refs.append(val)
    y = spec.get("y")
    if isinstance(y, str):
        refs.append(y)
    elif isinstance(y, list):
        refs.extend(y)

    missing = [c for c in refs if c not in colnames]
    if missing:
        raise ValueError(
            "chart spec 參照了不存在的欄位：" + ", ".join(missing)
            + "。可用欄位：" + ", ".join(sorted(colnames))
        )

    ctype = spec["chart_type"]
    if ctype in ("bar", "line", "scatter", "pareto", "radar") and not y:
        raise ValueError(f"{ctype} 圖需要指定 y 欄位")
    if ctype == "heatmap":
        if not spec.get("value"):
            raise ValueError("heatmap 需要 value（量值欄）")
        if not isinstance(spec.get("y"), str):
            raise ValueError("heatmap 需要 x 與 y 兩個維度欄位（y 為單一欄）")
    if ctype == "timeline" and not isinstance(spec.get("y"), str):
        raise ValueError("timeline 需要 y（泳道分類欄）")


def _prepare(records, spec):
    ctype = spec["chart_type"]
    x = spec["x"]
    y = spec.get("y")
    series = spec.get("series")
    agg = spec.get("aggregate")

    if ctype == "histogram":
        return {"values": [v for v in _numeric(_column(records, x)) if v is not None]}

    if ctype in ("pie", "donut"):
        labels_raw = _column(records, x)
        yvals = _numeric(_column(records, y)) if y else [1] * len(records)
        grouped = _aggregate(list(zip(labels_raw, yvals)), agg or "sum")
        labels = list(grouped.keys())
        values = [grouped[k] for k in labels]
        limit = spec.get("limit")
        if spec.get("sort") == "y":
            pairs = sorted(zip(labels, values), key=lambda t: t[1], reverse=True)
            labels, values = [p[0] for p in pairs], [p[1] for p in pairs]
        if limit:
            labels, values = labels[:limit], values[:limit]
        return {"labels": labels, "values": values}

    if ctype == "pareto":
        ycol = y if isinstance(y, str) else y[0]
        grouped = _aggregate(list(zip(_column(records, x), _numeric(_column(records, ycol)))), agg or "sum")
        items = sorted(grouped.items(), key=lambda kv: (kv[1] if kv[1] is not None else 0), reverse=True)
        labels = [k for k, _v in items]
        values = [(v or 0) for _k, v in items]
        limit = spec.get("limit")
        if limit:
            labels, values = labels[:limit], values[:limit]
        total = sum(values) or 1
        cum, cum_pct = 0.0, []
        for v in values:
            cum += v
            cum_pct.append(round(cum / total * 100, 2))
        return {"x": labels, "values": values, "cum_pct": cum_pct}

    if ctype == "heatmap":
        xs, ys = _column(records, x), _column(records, spec["y"])
        vs = _numeric(_column(records, spec["value"]))
        cols, rows = _unique_order(xs), _unique_order(ys)
        cells = {}
        for xv, yv, vv in zip(xs, ys, vs):
            cells.setdefault((yv, xv), []).append(vv)

        def _cell(vals):
            nums = [n for n in vals if n is not None]
            if agg == "count":
                return len(vals)
            if not nums:
                return 0
            if agg == "mean":
                return sum(nums) / len(nums)
            if agg == "min":
                return min(nums)
            if agg == "max":
                return max(nums)
            return sum(nums)

        matrix = [[_cell(cells.get((r, c), [])) for c in cols] for r in rows]
        return {"rows": rows, "cols": cols, "matrix": matrix}

    if ctype == "radar":
        axes = _unique_order(_column(records, x))
        xs_raw = _column(records, x)
        result = []
        if series:
            ycol = y if isinstance(y, str) else y[0]
            yvals = _numeric(_column(records, ycol))
            svals = _column(records, series)
            for sname in _unique_order(svals):
                pairs = [(xv, yv) for xv, yv, sv in zip(xs_raw, yvals, svals) if sv == sname]
                grouped = _aggregate(pairs, agg or "sum")
                result.append({"name": str(sname), "values": [grouped.get(a) for a in axes]})
        else:
            ycols = y if isinstance(y, list) else [y]
            for ycol in ycols:
                grouped = _aggregate(list(zip(xs_raw, _numeric(_column(records, ycol)))), agg or "sum")
                result.append({"name": ycol, "values": [grouped.get(a) for a in axes]})
        return {"axes": axes, "series": result}

    if ctype == "timeline":
        scol = spec.get("status")
        events = [{"lane": r.get(spec["y"]), "t": _to_datetime(r.get(x)),
                   "status": r.get(scol) if scol else None} for r in records]
        lanes = _unique_order([e["lane"] for e in events])
        return {"lanes": lanes, "events": events}

    if ctype == "scatter":
        ycol = y if isinstance(y, str) else y[0]
        xs, ys = _numeric(_column(records, x)), _numeric(_column(records, ycol))
        if series:
            groups = {}
            for sv, xv, yv in zip(_column(records, series), xs, ys):
                groups.setdefault(sv, ([], []))
                groups[sv][0].append(xv)
                groups[sv][1].append(yv)
            return {"scatter": [{"name": str(k), "x": gx, "y": gy} for k, (gx, gy) in groups.items()]}
        return {"scatter": [{"name": ycol, "x": xs, "y": ys}]}

    # bar / line
    xs_raw = _column(records, x)
    x_order = _unique_order(xs_raw)
    result = []
    if series:
        ycol = y if isinstance(y, str) else y[0]
        yvals = _numeric(_column(records, ycol))
        svals = _column(records, series)
        for sname in _unique_order(svals):
            pairs = [(xv, yv) for xv, yv, sv in zip(xs_raw, yvals, svals) if sv == sname]
            grouped = _aggregate(pairs, agg) if agg else {k: v for k, v in pairs}
            result.append({"name": str(sname), "y": [grouped.get(xk) for xk in x_order]})
    else:
        ycols = y if isinstance(y, list) else [y]
        for ycol in ycols:
            yvals = _numeric(_column(records, ycol))
            pairs = list(zip(xs_raw, yvals))
            grouped = _aggregate(pairs, agg) if agg else {k: v for k, v in pairs}
            result.append({"name": ycol, "y": [grouped.get(xk) for xk in x_order]})

    x_order, result = _apply_sort_limit(x_order, result, spec)
    return {"x": x_order, "series": result}


# --------------------------------------------------------------------------- #
# 後端：matplotlib
# --------------------------------------------------------------------------- #
# 專業配色盤（取代 matplotlib 預設藍/橘/綠）
_PALETTE = ["#4C72B0", "#DD8452", "#55A868", "#C44E52", "#8172B3",
            "#937860", "#DA8BC3", "#8C8C8C", "#CCB974", "#64B5CD"]


def _fmt_num(v):
    """給軸與數值標籤用：>=100 加千分位無小數；小數（如 0.44）保留原樣。"""
    if v is None:
        return ""
    return f"{v:,.0f}" if abs(v) >= 100 else f"{v:g}"


def _set_cjk_font(matplotlib):
    from matplotlib.font_manager import FontProperties, findfont
    for name in ("Noto Sans CJK TC", "Noto Sans CJK SC", "Microsoft JhengHei",
                 "PingFang TC", "WenQuanYi Zen Hei", "Arial Unicode MS"):
        try:
            findfont(FontProperties(family=name), fallback_to_default=False)
        except Exception:
            continue
        matplotlib.rcParams["font.sans-serif"] = [name]
        break
    matplotlib.rcParams["axes.unicode_minus"] = False


def _style_axes(ax):
    """統一的簡潔樣式：去上/右框、淡橫向格線、柔和刻度。"""
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.spines["left"].set_color("#cccccc")
    ax.spines["bottom"].set_color("#cccccc")
    ax.grid(axis="y", color="#e9e9e9", linewidth=0.8)
    ax.set_axisbelow(True)
    ax.tick_params(colors="#555555", length=0)


def _rotate_if_needed(ax, labels):
    """標籤太長或太多時旋轉，避免日期軸重疊。"""
    longest = max((len(str(v)) for v in labels), default=0)
    if longest > 6 or len(labels) > 8:
        for t in ax.get_xticklabels():
            t.set_rotation(45)
            t.set_horizontalalignment("right")


def _render_matplotlib(ctype, p, spec, out):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.ticker import FuncFormatter
    _set_cjk_font(matplotlib)

    if ctype == "radar":
        fig, ax = plt.subplots(figsize=(7.5, 7), subplot_kw={"projection": "polar"})
    else:
        fig, ax = plt.subplots(figsize=(9, 5.2))
    data_labels = bool(spec.get("data_labels"))
    yfmt = FuncFormatter(lambda v, _pos: _fmt_num(v))

    if ctype == "bar":
        x, series = p["x"], p["series"]
        n = max(len(series), 1)
        width = 0.8 / n
        idx = list(range(len(x)))
        for i, s in enumerate(series):
            offs = [j + (i - (n - 1) / 2) * width for j in idx]
            vals = [(v if v is not None else 0) for v in s["y"]]
            bars = ax.bar(offs, vals, width=width, label=s["name"], color=_PALETTE[i % len(_PALETTE)])
            if data_labels and hasattr(ax, "bar_label"):
                ax.bar_label(bars, labels=[_fmt_num(v) for v in vals], padding=2,
                             fontsize=8, color="#444444")
        ax.set_xticks(idx)
        ax.set_xticklabels([str(v) for v in x])
        _rotate_if_needed(ax, x)
        ax.yaxis.set_major_formatter(yfmt)
        if n > 1:
            ax.legend(frameon=False)
    elif ctype == "line":
        x, series = p["x"], p["series"]
        xi = list(range(len(x)))
        for i, s in enumerate(series):
            ys = [float("nan") if v is None else v for v in s["y"]]
            ax.plot(xi, ys, marker="o", markersize=4, linewidth=2,
                    label=s["name"], color=_PALETTE[i % len(_PALETTE)])
        ax.set_xticks(xi)
        ax.set_xticklabels([str(v) for v in x])
        _rotate_if_needed(ax, x)
        ax.yaxis.set_major_formatter(yfmt)
        if len(series) > 1:
            ax.legend(frameon=False)
    elif ctype == "scatter":
        for i, s in enumerate(p["scatter"]):
            xs = [a for a, b in zip(s["x"], s["y"]) if a is not None and b is not None]
            ys = [b for a, b in zip(s["x"], s["y"]) if a is not None and b is not None]
            ax.scatter(xs, ys, label=s["name"], color=_PALETTE[i % len(_PALETTE)], alpha=0.8)
        if len(p["scatter"]) > 1:
            ax.legend(frameon=False)
    elif ctype in ("pie", "donut"):
        wedge = {"edgecolor": "white", "linewidth": 1}
        if ctype == "donut":
            wedge["width"] = 0.42
        ax.pie(p["values"], labels=[str(v) for v in p["labels"]], autopct="%1.1f%%",
               colors=_PALETTE, textprops={"fontsize": 10}, wedgeprops=wedge)
        ax.axis("equal")
    elif ctype == "histogram":
        ax.hist(p["values"], bins=spec.get("bins", 10), color=_PALETTE[0], edgecolor="white")
        ax.yaxis.set_major_formatter(yfmt)
    elif ctype == "pareto":
        x, vals, cum = p["x"], p["values"], p["cum_pct"]
        idx = list(range(len(x)))
        bars = ax.bar(idx, vals, width=0.65, color=_PALETTE[0])
        if data_labels and hasattr(ax, "bar_label"):
            ax.bar_label(bars, labels=[_fmt_num(v) for v in vals], padding=2, fontsize=8, color="#444444")
        ax.set_xticks(idx)
        ax.set_xticklabels([str(v) for v in x])
        _rotate_if_needed(ax, x)
        ax.yaxis.set_major_formatter(yfmt)
        ax2 = ax.twinx()
        ax2.plot(idx, cum, color=_PALETTE[3], marker="o", markersize=4, linewidth=2)
        ax2.set_ylim(0, 105)
        ax2.yaxis.set_major_formatter(FuncFormatter(lambda v, _pos: f"{v:.0f}%"))
        ax2.axhline(80, color="#999999", linestyle="--", linewidth=0.8)
        ax2.spines["top"].set_visible(False)
        ax2.tick_params(colors="#555555", length=0)
    elif ctype == "heatmap":
        rows, cols, matrix = p["rows"], p["cols"], p["matrix"]
        im = ax.imshow(matrix, aspect="auto", cmap="YlGnBu")
        ax.set_xticks(range(len(cols)))
        ax.set_xticklabels([str(c) for c in cols])
        ax.set_yticks(range(len(rows)))
        ax.set_yticklabels([str(r) for r in rows])
        _rotate_if_needed(ax, cols)
        flat = [v for row in matrix for v in row]
        vmin, vmax = (min(flat), max(flat)) if flat else (0, 1)
        rng = (vmax - vmin) or 1
        for r in range(len(rows)):
            for c in range(len(cols)):
                val = matrix[r][c]
                # 深色格（值偏高）用白字，避免深底深字看不清
                tcolor = "white" if (val - vmin) / rng > 0.55 else "#333333"
                ax.text(c, r, _fmt_num(val), ha="center", va="center", fontsize=8, color=tcolor)
        ax.tick_params(length=0)
        fig.colorbar(im, ax=ax, shrink=0.85)
    elif ctype == "radar":
        axes, series = p["axes"], p["series"]
        n = len(axes)
        angles = [k / float(n) * 2 * math.pi for k in range(n)] if n else []
        angles = angles + angles[:1]
        for i, s in enumerate(series):
            vals = [(v if v is not None else 0) for v in s["values"]]
            vals = vals + vals[:1]
            color = _PALETTE[i % len(_PALETTE)]
            ax.plot(angles, vals, linewidth=2, label=s["name"], color=color)
            ax.fill(angles, vals, alpha=0.12, color=color)
        ax.set_xticks(angles[:-1])
        ax.set_xticklabels([str(a) for a in axes], fontsize=9)
        ax.tick_params(colors="#555555")
        if len(series) > 1:
            ax.legend(loc="upper right", bbox_to_anchor=(1.18, 1.10), frameon=False)
    elif ctype == "timeline":
        lanes, events = p["lanes"], p["events"]
        lane_idx = {lane: i for i, lane in enumerate(lanes)}
        statuses = _unique_order([e["status"] for e in events])
        scolor = {s: _PALETTE[i % len(_PALETTE)] for i, s in enumerate(statuses)}
        for e in events:
            if e["t"] is None:
                continue
            ax.scatter(e["t"], lane_idx[e["lane"]], s=90,
                       color=scolor.get(e["status"], _PALETTE[0]), edgecolor="white", zorder=3)
        ax.set_yticks(range(len(lanes)))
        ax.set_yticklabels([str(lane) for lane in lanes])
        ax.grid(axis="x", color="#eeeeee", linewidth=0.8)
        ax.set_axisbelow(True)
        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)
        ax.tick_params(colors="#555555", length=0)
        if any(e["status"] is not None for e in events):
            from matplotlib.lines import Line2D
            handles = [Line2D([0], [0], marker="o", color="white", markerfacecolor=c,
                              markersize=9, label=str(s)) for s, c in scolor.items()]
            ax.legend(handles=handles, frameon=False)
        fig.autofmt_xdate()

    if ctype in ("bar", "line", "scatter", "histogram", "pareto"):
        _style_axes(ax)
    ax.set_title(spec.get("title", ""), fontsize=13, fontweight="bold", pad=12, color="#222222")
    if ctype not in ("radar", "pie", "donut"):
        if spec.get("x_label"):
            ax.set_xlabel(spec["x_label"], color="#555555")
        if spec.get("y_label"):
            ax.set_ylabel(spec["y_label"], color="#555555")
    fig.tight_layout()
    fig.savefig(out, dpi=130)
    plt.close(fig)


# --------------------------------------------------------------------------- #
# 後端：plotly
# --------------------------------------------------------------------------- #
def _render_plotly(ctype, p, spec, out):
    if ctype not in ("bar", "line", "scatter", "pie", "histogram"):
        raise ValueError(f"plotly 後端尚未支援 {ctype}；請改用 backend: matplotlib")
    import plotly.graph_objects as go
    fig = go.Figure()

    if ctype == "bar":
        for s in p["series"]:
            fig.add_bar(x=[str(v) for v in p["x"]],
                        y=[(v if v is not None else 0) for v in s["y"]], name=s["name"])
    elif ctype == "line":
        for s in p["series"]:
            fig.add_scatter(x=[str(v) for v in p["x"]], y=s["y"], mode="lines+markers", name=s["name"])
    elif ctype == "scatter":
        for s in p["scatter"]:
            fig.add_scatter(x=s["x"], y=s["y"], mode="markers", name=s["name"])
    elif ctype == "pie":
        fig.add_pie(labels=[str(v) for v in p["labels"]], values=p["values"])
    elif ctype == "histogram":
        fig.add_histogram(x=p["values"], nbinsx=spec.get("bins", 10))

    fig.update_layout(title=spec.get("title", ""),
                      xaxis_title=spec.get("x_label"), yaxis_title=spec.get("y_label"))
    fig.write_html(out, include_plotlyjs=True)


# --------------------------------------------------------------------------- #
# 主流程
# --------------------------------------------------------------------------- #
def build_chart(dataset, spec, out_path):
    sc.validate_dataset(dataset)
    colnames = {c["name"] for c in dataset["schema"]}
    _check_columns(spec, colnames)

    prepared = _prepare(dataset["records"], spec)
    backend = spec.get("backend", "matplotlib")
    if backend == "matplotlib":
        _render_matplotlib(spec["chart_type"], prepared, spec, out_path)
    elif backend == "plotly":
        _render_plotly(spec["chart_type"], prepared, spec, out_path)
    else:
        raise ValueError(f"未知的 backend：{backend}")
    return out_path


def main():
    ap = argparse.ArgumentParser(description="Canonical Dataset + chart spec -> 圖檔")
    ap.add_argument("dataset", help="Canonical Dataset JSON 檔")
    ap.add_argument("--spec", required=True, help="chart spec JSON 檔")
    ap.add_argument("--out", help="輸出圖檔（省略則依後端命名 chart.png / chart.html）")
    args = ap.parse_args()

    for f, label in ((args.dataset, "資料集"), (args.spec, "chart spec")):
        if not Path(f).is_file():
            print(f"[錯誤] 找不到{label}檔案：{f}", file=sys.stderr)
            sys.exit(1)
    try:
        dataset = json.loads(Path(args.dataset).read_text(encoding="utf-8"))
        spec = json.loads(Path(args.spec).read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        print(f"[錯誤] JSON 解析失敗：{exc}", file=sys.stderr)
        sys.exit(1)

    out = args.out or ("chart.html" if spec.get("backend") == "plotly" else "chart.png")
    try:
        sc.validate(spec, sc.load_schema(SPEC_SCHEMA), label="chart spec")
        build_chart(dataset, spec, out)
    except (sc.SpecValidationError, ValueError, KeyError, TypeError) as exc:
        print(f"[錯誤] {exc}", file=sys.stderr)
        sys.exit(1)
    except ImportError as exc:
        backend = spec.get("backend", "matplotlib")
        pkg = "plotly" if backend == "plotly" else "matplotlib"
        print(f"[錯誤] 缺少繪圖套件（{backend} 後端）：{exc}。請安裝：pip install {pkg}", file=sys.stderr)
        sys.exit(1)

    print(f"已輸出圖檔：{out}（{spec['chart_type']} / {spec.get('backend', 'matplotlib')}）")


if __name__ == "__main__":
    main()
