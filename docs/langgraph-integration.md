# 用 langgraph 消費這些 skill

這份指南說明怎麼把 `skills/` 的邏輯接進 langgraph agent：**import 函式（不 subprocess）、Canonical Dataset 以物件在 state 流動、LLM 只在各 node 填 spec、產物寫進 per-run 目錄**。`test_skill_agent.py` 是這份指南的參考實作。

## 核心原則

1. **順序寫死在圖上**：`normalize → profile → transform → alert → chart → report` 是固定的邊，不由 LLM 決定「下一步用哪個 skill」。
2. **LLM 只填 spec**：每個需要判斷的 node，LLM 產生該步的 spec（JSON）；用該 skill 的 JSON Schema 驗證，**失敗把錯誤回饋給 LLM 重試**。
3. **資料在 state**：Canonical Dataset 以 Python dict 在 graph state 流動——**沒有共用檔、沒有 `.agent_workspace`、沒有多人碰撞**。
4. **只有「檔案產物」落地**：圖檔（PNG）、報告（MD/HTML/PDF）寫進 **per-run 目錄**（`tempfile.mkdtemp()` 或 `runs/<run_id>/`），跑完可清。
5. **確定性計算在 skill 函式裡**：LLM 不算數、不畫圖。

## skill → 函式對照

每個 skill 的 `scripts/*.py` 都把「純函式邏輯」與「`main()` CLI」分開，所以可直接 import 函式。

| skill | 模組 / 函式 | 輸入 | 輸出 | 建議 node |
|---|---|---|---|---|
| api-connector | `fetch_api.fetch(spec, sender=None, sleep=None)` | request spec | 原始 JSON / `{"records":[…]}` | connect（det；spec 可存檔重用） |
| api-response-normalizer | `inspect_response.find_arrays(data)` | 原始 JSON | 陣列/候選 record_path | inspect（det） |
| " | `normalize.normalize(raw, spec, generated_at=None)` | 原始 JSON + mapping spec | **Canonical Dataset** | author mapping（LLM）→ normalize（det） |
| tabular-profile | `profile.build_profile(dataset, top_n=5)` | Canonical Dataset | profile dict（warnings 等） | profile（det） |
| data-transform | `transform.run_pipeline(dataset, spec, generated_at=None)` | Canonical Dataset + transform spec | **Canonical Dataset** | author transform（LLM）→ transform（det） |
| alert-evaluator | `evaluate_alerts.evaluate(dataset, spec)` | Canonical Dataset + rule spec | 告警報告 dict | author alert（LLM）→ evaluate（det） |
| chart-builder | `render_chart.build_chart(dataset, spec, out_path)` | Canonical Dataset + chart spec + 路徑 | 寫出圖檔（回傳路徑） | author chart（LLM）→ render（det，寫 per-run 目錄） |
| report-builder | `build_report.build_document(spec, base_dir)` + `render_markdown/render_html/render_csv(title, doc)` + `render_pdf(title, doc, out)` | report spec（table section 可 inline records） | 報告字串/檔 | report（det 組裝） |

共用核心 `skill_core`：`validate(instance, schema, label)`、`validate_dataset(ds)`、`load_schema(path)`、`eval_expr(expr, row)`、`make_dataset(records, …)`、`SpecValidationError`。

## state 設計（TypedDict）

```python
class PipelineState(TypedDict, total=False):
    raw: Any            # 原始 API 回傳
    request: str        # 使用者需求（自然語言）
    run_dir: str        # per-run 產物目錄
    mapping_spec: dict
    dataset: dict       # Canonical Dataset（正規化後）
    profile: dict
    transform_spec: dict
    transformed: dict   # Canonical Dataset（轉換後）
    alert_spec: dict
    alerts: dict
    chart_spec: dict
    chart_path: str
    report_paths: list
```

## LLM 填 spec 的重試模式

```python
def author_and_execute(llm, kind, schema, instruction, context, execute, max_attempts=3):
    # 1. LLM 依 instruction + schema + context 產生 JSON
    # 2. sc.validate(spec, schema) 驗證 → 失敗把錯誤回饋、重試
    # 3. execute(spec) 執行 skill 函式 → 失敗把錯誤回饋、重試
    # 回傳 (spec, result)
```
skill 的「參照不存在欄位就報錯並列出可用欄位」「window 需要 function 與 as」等 loud-fail 訊息，在這裡就是給 LLM 的**重試教學訊號**。

## 為什麼這解掉了測試時的痛

| 裸 LLM 迴圈的痛 | langgraph 怎麼解 |
|---|---|
| 只做 1/3 步就停、順序亂 | node 順序寫死 |
| 找不到檔案就捏造資料 | state 傳物件，沒有「輸入檔」 |
| 共用 workspace 多人碰撞 | 中間資料在 state；產物用 per-run 目錄 |
| 壞 spec | node 內驗證失敗→retry |
| 要分支/審核 | conditional edges / checkpoint |

## 導入到新專案要帶什麼

- **`core/`（skill_core）** → `pip install -e core`（有 pyproject.toml）或放 PYTHONPATH。
- **需要的 `skills/<name>/` 資料夾**（只帶用到的）。
- **pip 依賴**：`jsonschema`（core 驗證）、`matplotlib`/`plotly`（chart）、`weasyprint`（report PDF）。其餘 skill 只用標準函式庫（data-transform 是純 Python、無 pandas）。
- **不用帶**：`test_skill_agent.py`、`run_all_checks.py`、`tmp_data/`、`docs/`——那些是開發/測試腳手架。

## 進一步（多來源、開放式需求）

- **每個 API 一份 mapping spec，存起來重用**：已知來源直接套，只有全新來源才叫 LLM 依 `inspect` 現場生。
- **語意層**：把各來源欄位對映到共同業務概念（Canonical Dataset 的 `semantic` 欄位是起點），下游操作業務概念而非來源欄名。
- **planner node**：開放式需求時，讓一個 LLM node 依 `profile` 產出「要做哪些轉換/畫哪些圖」的結構化 plan，再由確定性 node 執行。
