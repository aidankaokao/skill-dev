#!/usr/bin/env python3
"""從 report spec 組裝報告，輸出 Markdown / HTML / PDF / CSV。

用法:
    python build_report.py --spec <report.json> [--out-dir DIR] [--basename report]

單一文件模型（sections）→ 多渲染器。sections 可引用其他 skill 的產出：
資料表（Canonical Dataset）、圖檔（chart-builder 的 PNG）、告警（alert-evaluator 的報告）。
"""
import argparse
import base64
import csv
import io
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
SPEC_SCHEMA = HERE.parent / "references" / "report-spec.schema.json"

_SEV_COLOR = {"critical": "#c0392b", "warning": "#e67e22", "info": "#2980b9"}


# --------------------------------------------------------------------------- #
# 小工具
# --------------------------------------------------------------------------- #
def _fmt(value):
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def _load_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _resolve(base_dir, path):
    p = Path(path)
    return p if p.is_absolute() else (base_dir / p)


# --------------------------------------------------------------------------- #
# 解析 sections（把引用的資料載入、算好欄與列）
# --------------------------------------------------------------------------- #
def _dataset_columns(schema, records):
    if schema:
        return [c["name"] for c in schema]
    cols = []
    for r in records:
        for k in r:
            if k not in cols:
                cols.append(k)
    return cols


def _resolve_table(section, base_dir):
    if "dataset" in section:
        data = _load_json(_resolve(base_dir, section["dataset"]))
        records, schema = data.get("records", []), data.get("schema")
    else:
        records, schema = section.get("records", []), section.get("schema")
    if not records and "records" not in section and "dataset" not in section:
        raise ValueError("table section 需要 dataset 或 records")
    cols = section.get("columns") or _dataset_columns(schema, records)
    limit = section.get("limit")
    rows = [[rec.get(c) for c in cols] for rec in (records[:limit] if limit else records)]
    return {"type": "table", "caption": section.get("caption"), "columns": cols, "rows": rows}


def _resolve_alerts(section, base_dir):
    if "source" in section:
        report = _load_json(_resolve(base_dir, section["source"]))
        alerts = report.get("alerts", [])
    else:
        alerts = section.get("alerts", [])
    return {"type": "alerts", "caption": section.get("caption"), "alerts": alerts}


def build_document(spec, base_dir):
    sections = []
    for i, s in enumerate(spec["sections"]):
        t = s.get("type")
        if t == "heading":
            sections.append({"type": "heading", "text": s.get("text", ""), "level": s.get("level", 2)})
        elif t == "text":
            sections.append({"type": "text", "text": s.get("text", "")})
        elif t == "table":
            sections.append(_resolve_table(s, base_dir))
        elif t == "metrics":
            sections.append({"type": "metrics", "caption": s.get("caption"), "items": s.get("items", [])})
        elif t == "alerts":
            sections.append(_resolve_alerts(s, base_dir))
        elif t == "image":
            path = _resolve(base_dir, s["path"]) if "path" in s else None
            sections.append({"type": "image", "caption": s.get("caption"),
                             "path": str(path) if path else None,
                             "exists": bool(path and path.is_file())})
        else:
            raise ValueError(f"sections[{i}] 未知的 type：{t}")
    return sections


# --------------------------------------------------------------------------- #
# 渲染器：Markdown
# --------------------------------------------------------------------------- #
def render_markdown(title, sections):
    out = [f"# {title}", ""]
    for s in sections:
        if s["type"] == "heading":
            out += ["#" * max(1, min(6, s["level"])) + " " + s["text"], ""]
        elif s["type"] == "text":
            out += [s["text"], ""]
        elif s["type"] == "table":
            if s["caption"]:
                out += [f"**{s['caption']}**", ""]
            out.append("| " + " | ".join(s["columns"]) + " |")
            out.append("| " + " | ".join("---" for _ in s["columns"]) + " |")
            for row in s["rows"]:
                out.append("| " + " | ".join(_fmt(v) for v in row) + " |")
            out.append("")
        elif s["type"] == "metrics":
            if s["caption"]:
                out += [f"**{s['caption']}**", ""]
            for m in s["items"]:
                out.append(f"- **{m.get('label', '')}**：{_fmt(m.get('value'))}")
            out.append("")
        elif s["type"] == "alerts":
            if s["caption"]:
                out += [f"**{s['caption']}**", ""]
            if not s["alerts"]:
                out.append("- （無告警）")
            for a in s["alerts"]:
                out.append(f"- **[{str(a.get('severity', '')).upper()}]** {a.get('message', '')}")
            out.append("")
        elif s["type"] == "image":
            if s["exists"]:
                out.append(f"![{s['caption'] or ''}]({s['path']})")
            else:
                out.append(f"_[缺少圖檔：{s['path']}]_")
            if s["caption"]:
                out.append(f"*{s['caption']}*")
            out.append("")
    return "\n".join(out).rstrip() + "\n"


# --------------------------------------------------------------------------- #
# 渲染器：HTML（自包含，圖片以 base64 內嵌）
# --------------------------------------------------------------------------- #
def _esc(v):
    return (str(v).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))


_HTML_STYLE = """
body{font-family:-apple-system,"Noto Sans CJK TC","Microsoft JhengHei",sans-serif;
  max-width:900px;margin:2rem auto;padding:0 1rem;color:#222;line-height:1.6}
table{border-collapse:collapse;margin:1rem 0;width:100%}
th,td{border:1px solid #ccc;padding:.4rem .6rem;text-align:left}
th{background:#f4f4f4}
.caption{font-weight:600;margin:.8rem 0 .3rem}
.alert{padding:.4rem .6rem;border-left:4px solid #999;margin:.3rem 0;background:#fafafa}
img{max-width:100%;height:auto}
"""


def render_html(title, sections):
    parts = [f"<!doctype html><html><head><meta charset='utf-8'><title>{_esc(title)}</title>",
             f"<style>{_HTML_STYLE}</style></head><body>", f"<h1>{_esc(title)}</h1>"]
    for s in sections:
        if s["type"] == "heading":
            lvl = max(1, min(6, s["level"]))
            parts.append(f"<h{lvl}>{_esc(s['text'])}</h{lvl}>")
        elif s["type"] == "text":
            parts.append(f"<p>{_esc(s['text'])}</p>")
        elif s["type"] == "table":
            if s["caption"]:
                parts.append(f"<div class='caption'>{_esc(s['caption'])}</div>")
            head = "".join(f"<th>{_esc(c)}</th>" for c in s["columns"])
            body = "".join("<tr>" + "".join(f"<td>{_esc(_fmt(v))}</td>" for v in row) + "</tr>"
                           for row in s["rows"])
            parts.append(f"<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>")
        elif s["type"] == "metrics":
            if s["caption"]:
                parts.append(f"<div class='caption'>{_esc(s['caption'])}</div>")
            items = "".join(f"<li><b>{_esc(m.get('label', ''))}</b>：{_esc(_fmt(m.get('value')))}</li>"
                            for m in s["items"])
            parts.append(f"<ul>{items}</ul>")
        elif s["type"] == "alerts":
            if s["caption"]:
                parts.append(f"<div class='caption'>{_esc(s['caption'])}</div>")
            if not s["alerts"]:
                parts.append("<div class='alert'>（無告警）</div>")
            for a in s["alerts"]:
                sev = str(a.get("severity", "")).lower()
                color = _SEV_COLOR.get(sev, "#999")
                parts.append(f"<div class='alert' style='border-color:{color}'>"
                             f"<b style='color:{color}'>[{_esc(sev.upper())}]</b> {_esc(a.get('message', ''))}</div>")
        elif s["type"] == "image":
            if s["exists"]:
                data = base64.b64encode(Path(s["path"]).read_bytes()).decode("ascii")
                parts.append(f"<img alt='{_esc(s['caption'] or '')}' src='data:image/png;base64,{data}'>")
            else:
                parts.append(f"<p><em>[缺少圖檔：{_esc(s['path'])}]</em></p>")
            if s["caption"]:
                parts.append(f"<div class='caption'>{_esc(s['caption'])}</div>")
    parts.append("</body></html>")
    return "".join(parts)


# --------------------------------------------------------------------------- #
# 渲染器：CSV（只匯出 table 與 metrics）
# --------------------------------------------------------------------------- #
def render_csv(title, sections):
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow([f"# {title}"])
    for s in sections:
        if s["type"] == "table":
            w.writerow([])
            if s["caption"]:
                w.writerow([f"# {s['caption']}"])
            w.writerow(s["columns"])
            for row in s["rows"]:
                w.writerow([_fmt(v) for v in row])
        elif s["type"] == "metrics":
            w.writerow([])
            if s["caption"]:
                w.writerow([f"# {s['caption']}"])
            for m in s["items"]:
                w.writerow([m.get("label", ""), _fmt(m.get("value"))])
    return buf.getvalue()


# --------------------------------------------------------------------------- #
# 渲染器：PDF（HTML -> PDF，需 weasyprint）
# --------------------------------------------------------------------------- #
def render_pdf(title, sections, out_path):
    try:
        from weasyprint import HTML
    except ImportError as exc:
        raise ImportError(f"PDF 需要 weasyprint：pip install weasyprint（{exc}）")
    HTML(string=render_html(title, sections)).write_pdf(out_path)


RENDERERS = {
    "markdown": ("md", lambda title, secs: render_markdown(title, secs)),
    "html": ("html", lambda title, secs: render_html(title, secs)),
    "csv": ("csv", lambda title, secs: render_csv(title, secs)),
}


def main():
    ap = argparse.ArgumentParser(description="report spec -> 報告（md/html/pdf/csv）")
    ap.add_argument("--spec", required=True, help="report spec JSON 檔")
    ap.add_argument("--out-dir", default=".", help="輸出目錄（預設當前目錄）")
    ap.add_argument("--basename", default="report", help="輸出檔名（不含副檔名）")
    args = ap.parse_args()

    if not Path(args.spec).is_file():
        print(f"[錯誤] 找不到 report spec 檔案：{args.spec}", file=sys.stderr)
        sys.exit(1)
    try:
        spec = _load_json(args.spec)
    except json.JSONDecodeError as exc:
        print(f"[錯誤] JSON 解析失敗：{exc}", file=sys.stderr)
        sys.exit(1)

    base_dir = Path(args.spec).resolve().parent
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    title = spec.get("title", args.basename)
    formats = spec.get("formats", ["markdown"])

    try:
        sc.validate(spec, sc.load_schema(SPEC_SCHEMA), label="report spec")
        sections = build_document(spec, base_dir)
    except (sc.SpecValidationError, ValueError, KeyError, TypeError) as exc:
        print(f"[錯誤] {exc}", file=sys.stderr)
        sys.exit(1)

    written = []
    for fmt in formats:
        try:
            if fmt == "pdf":
                out_path = out_dir / f"{args.basename}.pdf"
                render_pdf(title, sections, str(out_path))
            elif fmt in RENDERERS:
                ext, fn = RENDERERS[fmt]
                out_path = out_dir / f"{args.basename}.{ext}"
                out_path.write_text(fn(title, sections), encoding="utf-8")
            else:
                print(f"[warn] 未知的格式，略過：{fmt}", file=sys.stderr)
                continue
            written.append(str(out_path))
        except ImportError as exc:
            print(f"[錯誤] {exc}", file=sys.stderr)
            sys.exit(1)

    print("已輸出報告：\n  " + "\n  ".join(written))


if __name__ == "__main__":
    main()
