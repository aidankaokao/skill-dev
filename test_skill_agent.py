#!/usr/bin/env python3
"""langgraph pipeline：原始 API 資料 → 報表，示範用固定的圖串接各 skill。

與舊版（裸 LLM 工具迴圈）不同，這一版：
  - 節點順序寫死（normalize→profile→transform→alert→chart→report），不由 LLM 決定下一步；
  - Canonical Dataset 以物件在 graph state 流動，**不用 .agent_workspace 共用檔**；
  - LLM 只在需要判斷的節點「填 spec」，用該 skill 的 JSON Schema 驗證、失敗回饋重試；
  - 圖檔/報告寫進「該次執行的暫存目錄」（per-run，非共用）。

前置：
  pip install langgraph jsonschema matplotlib
  pip install langchain-openai         # 用 openai/openrouter 時
  pip install langchain-ollama         # 用本地 ollama 時
  pip install -e core                  # 或靠腳本自動尋徑

執行：
  python test_skill_agent.py --data tmp_data/sales_events_nested.json \
      --provider openai --model gpt-4o --api-key sk-... \
      --request "彙整各品類營收並畫圖、標出高額訂單、生成報表"
"""
import argparse
import importlib.util
import json
import os
import re
import sys
import tempfile
from pathlib import Path
from typing import Any, TypedDict

PROJECT_ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(PROJECT_ROOT / "core"))
try:
    import skill_core as sc
except ImportError as e:
    sys.exit(f"缺少 skill_core：{e}\n請先 pip install -e core 或確認 core/ 存在\n")

# --------------------------------------------------------------------------- #
# 以 import 方式載入各 skill 的「純函式」（用唯一模組名避免與 stdlib profile 衝突）
# --------------------------------------------------------------------------- #
def _load(name, relpath):
    path = PROJECT_ROOT / relpath
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


inspect_mod = _load("skill_inspect", "skills/api-response-normalizer/scripts/inspect_response.py")
normalize_mod = _load("skill_normalize", "skills/api-response-normalizer/scripts/normalize.py")
profile_mod = _load("skill_profile", "skills/tabular-profile/scripts/profile.py")
transform_mod = _load("skill_transform", "skills/data-transform/scripts/transform.py")
alert_mod = _load("skill_alert", "skills/alert-evaluator/scripts/evaluate_alerts.py")
chart_mod = _load("skill_chart", "skills/chart-builder/scripts/render_chart.py")
report_mod = _load("skill_report", "skills/report-builder/scripts/build_report.py")

_S = PROJECT_ROOT / "skills"
MAPPING_SCHEMA = sc.load_schema(_S / "api-response-normalizer/references/mapping-spec.schema.json")
TRANSFORM_SCHEMA = sc.load_schema(_S / "data-transform/references/transform-spec.schema.json")
ALERT_SCHEMA = sc.load_schema(_S / "alert-evaluator/references/alert-spec.schema.json")
CHART_SCHEMA = sc.load_schema(_S / "chart-builder/references/chart-spec.schema.json")
REPORT_SCHEMA = sc.load_schema(_S / "report-builder/references/report-spec.schema.json")

DEFAULT_PROVIDER = os.environ.get("SKILL_TEST_PROVIDER", "ollama")
DEFAULT_MODEL = os.environ.get("SKILL_TEST_MODEL", "qwen3.5:27b")
DEFAULT_BASE_URL = os.environ.get("SKILL_TEST_BASE_URL")
DEFAULT_API_KEY = os.environ.get("SKILL_TEST_API_KEY") or os.environ.get("OPENAI_API_KEY")
DEFAULT_REQUEST = "彙整這份資料：做適當的分組聚合，畫一張合適的圖，標出明顯的異常，並生成報表。"
# 運算式語法提示：LLM 常踩 OR/if(...) 這類非 Python 語法，先提醒可少繞幾次重試
EXPR_SYNTAX = ("運算式語法：布林用 or/and/not（小寫，不是 OR/AND）；三元用「a if 條件 else b」"
               "（不是 if(a,b,c)）；字串比較用 ==；欄名用攤平後的 dotted 名稱（如 node.status）。")

_LLM = None


# --------------------------------------------------------------------------- #
# LLM
# --------------------------------------------------------------------------- #
def build_llm(provider, model, base_url, api_key, temperature=0):
    if provider == "openai":
        try:
            from langchain_openai import ChatOpenAI
        except ImportError as e:
            sys.exit(f"缺少套件：{e}\n請先安裝：pip install langchain-openai\n")
        kwargs = {"model": model, "temperature": temperature}
        if base_url:
            kwargs["base_url"] = base_url
        if api_key:
            kwargs["api_key"] = api_key
        return ChatOpenAI(**kwargs)
    try:
        from langchain_ollama import ChatOllama
    except ImportError as e:
        sys.exit(f"缺少套件：{e}\n請先安裝：pip install langchain-ollama\n")
    return ChatOllama(model=model, base_url=base_url, temperature=temperature)


def _extract_json(text):
    text = (text or "").strip()
    m = re.search(r"```(?:json)?\s*(.*?)```", text, re.DOTALL)
    if m:
        text = m.group(1).strip()
    start, end = text.find("{"), text.rfind("}")
    if start != -1 and end != -1 and end > start:
        text = text[start:end + 1]
    return json.loads(text)


def author_and_execute(kind, schema, instruction, context, execute, max_attempts=4):
    """LLM 依 schema+情境產生 spec → 驗證 → 執行 skill 函式；失敗把錯誤回饋重試。"""
    from langchain_core.messages import SystemMessage, HumanMessage
    sysmsg = ("你是只輸出 JSON 的助理。依任務與 JSON Schema 產生「一個」JSON 物件；"
              "只輸出 JSON，不要 markdown 圍欄、不要任何解說。")
    user = (f"任務：{instruction}\n\n必須符合的 JSON Schema：\n"
            f"{json.dumps(schema, ensure_ascii=False)}\n\n"
            f"情境（真實資料/剖析結果，據此填欄位）：\n{context}")
    messages = [SystemMessage(content=sysmsg), HumanMessage(content=user)]
    last = None
    for attempt in range(1, max_attempts + 1):
        ai = _LLM.invoke(messages)
        messages.append(ai)
        content = ai.content if isinstance(ai.content, str) else str(ai.content)
        try:
            spec = _extract_json(content)
            sc.validate(spec, schema, label=kind)
        except Exception as e:
            last = f"spec 格式/schema 錯誤：{e}"
            print(f"      · {kind} 第 {attempt} 次失敗：{str(last)[:160]}")
            messages.append(HumanMessage(content=f"{last}。請只輸出修正後、符合 schema 的 JSON。"))
            continue
        try:
            result = execute(spec)
        except Exception as e:
            last = f"執行失敗：{e}"
            print(f"      · {kind} 第 {attempt} 次失敗：{str(last)[:160]}")
            messages.append(HumanMessage(content=f"{last}。請修正 spec，只輸出 JSON。"))
            continue
        return spec, result
    raise RuntimeError(f"{kind} 產生失敗（{max_attempts} 次）：{last}")


# --------------------------------------------------------------------------- #
# graph state 與節點
# --------------------------------------------------------------------------- #
class PipelineState(TypedDict, total=False):
    raw: Any
    request: str
    run_dir: str
    mapping_spec: dict
    dataset: dict
    profile: dict
    transform_spec: dict
    transformed: dict
    alert_spec: dict
    alerts: dict
    chart_spec: dict
    chart_path: str
    report_spec: dict
    report_paths: list


def _n(msg):
    print(f"  ▶ {msg}")


def node_normalize(state):
    _n("normalize：探測結構 → LLM 填 mapping spec → 正規化")
    raw = state["raw"]
    candidates = [a for a in inspect_mod.find_arrays(raw) if "sample_keys" in a]
    candidates.sort(key=lambda a: a["length"], reverse=True)
    ctx = ("record_path 候選（依長度排序，第一個最可能是主記錄集）：\n"
           + json.dumps([{k: a[k] for k in ("path", "length", "sample_keys")} for a in candidates],
                        ensure_ascii=False))
    spec, dataset = author_and_execute(
        "mapping spec", MAPPING_SCHEMA,
        "把這個 API 回傳正規化成 Canonical Dataset：選對 record_path、flatten 巢狀物件；"
        "帶前導零的 id 用 overrides 設成 dtype=text。",
        ctx, lambda s: normalize_mod.normalize(raw, s))
    _n(f"  → {dataset['meta']['rows']} 筆、{len(dataset['schema'])} 欄")
    return {"mapping_spec": spec, "dataset": dataset}


def node_profile(state):
    _n("profile：剖析資料品質")
    prof = profile_mod.build_profile(state["dataset"])
    _n(f"  → {prof['shape']['rows']}x{prof['shape']['columns']}，{len(prof.get('warnings', []))} 則警訊")
    return {"profile": prof}


def node_transform(state):
    _n("transform：LLM 填 transform spec → 執行")
    ds, prof = state["dataset"], state["profile"]
    cols = [(c["name"], c["dtype"], c.get("semantic")) for c in ds["schema"]]
    ctx = (f"使用者需求：{state.get('request', '')}\n"
           f"欄位(name,dtype,semantic)：{json.dumps(cols, ensure_ascii=False)}\n"
           f"品質警訊：{json.dumps(prof.get('warnings', []), ensure_ascii=False)}\n"
           "運算式/欄名一律用攤平後的名稱（如 customer.tier）。")
    spec, transformed = author_and_execute(
        "transform spec", TRANSFORM_SCHEMA,
        "依需求做業務轉換（derive/aggregate/sort/limit/window 等 op 管線）。"
        "【重要，分離關注點】transform 只負責『聚合／衍生／排序』，且要**保留所有分組**；"
        "『標出／篩選某些特定交易、告警門檻』**不要**放進 transform（那是下游 alert 的職責）——"
        "除非使用者明確要求只留部分列，否則不要因為某個門檻就把分組濾掉。\n"
        + EXPR_SYNTAX + "\n"
        "aggregate 的 aggregations 必須是「陣列」，每項是物件。正確範例：\n"
        '{"pipeline":[{"op":"derive","column":"margin","expr":"revenue - cost"},'
        '{"op":"aggregate","group_by":["product.category"],'
        '"aggregations":[{"column":"revenue","func":"sum","as":"revenue_total"},'
        '{"column":"margin","func":"sum","as":"margin_total"}]},'
        '{"op":"sort","by":[{"column":"revenue_total","order":"desc"}]}]}',
        ctx, lambda s: transform_mod.run_pipeline(ds, s))
    _n(f"  → {transformed['meta']['rows']} 筆、{len(transformed['schema'])} 欄")
    return {"transform_spec": spec, "transformed": transformed}


def node_alert(state):
    _n("alert：LLM 填 rule spec → 評估（對正規化後的原始資料）")
    ds = state["dataset"]
    ctx = (f"使用者需求：{state.get('request', '')}\n"
           f"可用欄位（原始正規化資料）：{[c['name'] for c in ds['schema']]}")
    try:
        spec, report = author_and_execute(
            "alert spec", ALERT_SCHEMA,
            "依需求產生告警規則。要『標出／列出符合條件的每一筆交易』時用 scope=row 的 when 條件"
            "（每筆命中各產生一則告警）；要『整體指標超標』才用 scope=aggregate。"
            "需求沒明講就產一條合理門檻。\n" + EXPR_SYNTAX,
            ctx, lambda s: alert_mod.evaluate(ds, s))
        sm = report["summary"]
        _n(f"  → {sm['total']} 則（critical {sm['by_severity']['critical']}、warning {sm['by_severity']['warning']}）")
        return {"alert_spec": spec, "alerts": report}
    except RuntimeError as e:
        _n(f"  → 略過告警：{str(e)[:120]}")
        return {"alerts": {"summary": {"total": 0, "by_severity": {"critical": 0, "warning": 0, "info": 0}}, "alerts": []}}


def node_chart(state):
    _n("chart：LLM 填 chart spec → 渲染（寫 per-run 目錄）")
    tds = state["transformed"]
    out = str(Path(state["run_dir"]) / "chart.png")
    cols = [(c["name"], c["dtype"], c.get("semantic")) for c in tds["schema"]]
    ctx = (f"使用者需求：{state.get('request', '')}\n"
           f"可用欄位（轉換後資料）(name,dtype,semantic)：{json.dumps(cols, ensure_ascii=False)}\n"
           "backend 用 matplotlib。")
    try:
        spec, _r = author_and_execute(
            "chart spec", CHART_SCHEMA,
            "依需求與可用欄位選一種合適的圖並填 chart spec。",
            ctx, lambda s: chart_mod.build_chart(tds, s, out))
        _n(f"  → {out}（{spec.get('chart_type')}）")
        return {"chart_spec": spec, "chart_path": out}
    except RuntimeError as e:
        _n(f"  → 略過圖表：{str(e)[:120]}")
        return {}


def node_report(state):
    _n("report：組裝報表（MD/HTML）")
    run_dir = Path(state["run_dir"])
    tds = state["transformed"]
    sections = [
        {"type": "heading", "text": "資料摘要", "level": 2},
        {"type": "text", "text": f"需求：{state.get('request', '')}"},
        {"type": "table", "records": tds["records"], "schema": tds["schema"], "caption": "轉換後資料"},
    ]
    if state.get("chart_path"):
        sections.append({"type": "image", "path": state["chart_path"], "caption": "圖表"})
    sections.append({"type": "alerts", "alerts": state.get("alerts", {}).get("alerts", []), "caption": "告警"})
    report_spec = {"spec_version": "1.0", "kind": "report", "title": "自動生成報表",
                   "formats": ["markdown", "html"], "sections": sections}
    sc.validate(report_spec, REPORT_SCHEMA, label="report spec")
    doc = report_mod.build_document(report_spec, run_dir)
    (run_dir / "report.md").write_text(report_mod.render_markdown(report_spec["title"], doc), encoding="utf-8")
    (run_dir / "report.html").write_text(report_mod.render_html(report_spec["title"], doc), encoding="utf-8")
    paths = [str(run_dir / "report.md"), str(run_dir / "report.html")]
    _n(f"  → {paths}")
    return {"report_spec": report_spec, "report_paths": paths}


def build_graph():
    try:
        from langgraph.graph import StateGraph, END
    except ImportError as e:
        sys.exit(f"缺少套件：{e}\n請先安裝：pip install langgraph\n")
    g = StateGraph(PipelineState)
    g.add_node("normalize", node_normalize)
    g.add_node("profile", node_profile)
    g.add_node("transform", node_transform)
    g.add_node("alert", node_alert)
    g.add_node("chart", node_chart)
    g.add_node("report", node_report)
    g.set_entry_point("normalize")
    for a, b in (("normalize", "profile"), ("profile", "transform"), ("transform", "alert"),
                 ("alert", "chart"), ("chart", "report")):
        g.add_edge(a, b)
    g.add_edge("report", END)
    return g.compile()


def parse_args():
    ap = argparse.ArgumentParser(description="langgraph pipeline：原始資料 → 報表")
    ap.add_argument("--data", required=True, help="原始 API 回傳 JSON 檔（如 tmp_data/sales_events_nested.json）")
    ap.add_argument("--request", default=DEFAULT_REQUEST, help="自然語言需求")
    ap.add_argument("--out-dir", help="產物目錄（省略則用專案內 reports/run_XXXX/，per-run 隔離）")
    ap.add_argument("--provider", choices=["ollama", "openai"], default=DEFAULT_PROVIDER)
    ap.add_argument("--model", default=DEFAULT_MODEL)
    ap.add_argument("--base-url", default=DEFAULT_BASE_URL)
    ap.add_argument("--api-key", default=DEFAULT_API_KEY)
    return ap.parse_args()


def main():
    args = parse_args()
    if not Path(args.data).is_file():
        sys.exit(f"找不到資料檔：{args.data}")
    raw = json.loads(Path(args.data).read_text(encoding="utf-8"))
    if args.out_dir:
        run_dir = Path(args.out_dir)
        run_dir.mkdir(parents=True, exist_ok=True)
    else:
        reports_root = PROJECT_ROOT / "reports"
        reports_root.mkdir(parents=True, exist_ok=True)
        run_dir = Path(tempfile.mkdtemp(prefix="run_", dir=str(reports_root)))

    base_url = args.base_url or ("http://localhost:11434" if args.provider == "ollama" else None)
    global _LLM
    _LLM = build_llm(args.provider, args.model, base_url, args.api_key)

    print(f"供應商：{args.provider}｜模型：{args.model}")
    print(f"資料：{args.data}")
    print(f"產物目錄（per-run，非共用）：{run_dir}")
    print(f"需求：{args.request}\n")

    app = build_graph()
    try:
        final = app.invoke({"raw": raw, "request": args.request, "run_dir": str(run_dir)})
    except Exception as exc:
        print(f"\n[pipeline 失敗] {type(exc).__name__}: {exc}")
        sys.exit(1)

    print("\n=== 完成 ===")
    for p in final.get("report_paths", []):
        print(f"報表：{p}")
    if final.get("chart_path"):
        print(f"圖表：{final['chart_path']}")
    summ = final.get("alerts", {}).get("summary", {})
    print(f"告警：{summ.get('total', 0)} 則｜轉換後資料：{final.get('transformed', {}).get('meta', {}).get('rows', '?')} 筆")


if __name__ == "__main__":
    main()
