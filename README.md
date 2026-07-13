# skill-dev

存放各式各樣專業 **Claude Skill** 的專案。每個 skill 以 Claude 的 `SKILL.md` 格式撰寫。

## 專案結構

```
skill-dev/
├── README.md              # 本檔案：專案總覽
├── CLAUDE.md              # 給 Claude 的專案說明與慣例
├── run_all_checks.py      # 一鍵總驗收：跑所有 smoke + 對每個 skill 跑 lint
├── test_skill_agent.py    # 用 LLM 端到端觀察 skill 是否被觸發（ollama / openai / openrouter）
├── docs/
│   ├── roadmap.md         # skill 開發藍圖與核心架構原則
│   └── contracts/         # 標準資料契約（Canonical Dataset）與 spec 慣例
├── core/                  # skill_core：Canonical Dataset + spec 驗證 + 共用運算式求值
└── skills/                # 所有 skill 都放在這裡，一個 skill 一個資料夾
    ├── api-connector/           # 抓資料（auth/分頁/重試）
    ├── api-response-normalizer/ # 正規化成 Canonical Dataset
    ├── tabular-profile/         # 剖析資料品質
    ├── data-transform/          # 業務轉換（宣告式 op 管線）
    ├── alert-evaluator/         # 告警（門檻/指標）
    ├── chart-builder/           # 圖表（matplotlib / plotly）
    ├── report-builder/          # 報告（MD / HTML / PDF / CSV）
    ├── skill-scaffold/          # 建立/檢查 skill 的 meta-skill
    └── csv-summary/             # 最初的範例
        └── (SKILL.md, scripts/, references/, assets/, tests/)
```

## 資料鏈路與資料流對照表

這些 skill 組成一條可組合的資料鏈路。核心設計：**LLM 只填 spec、串流程；確定性計算全在腳本裡；
階段之間用同一種格式 Canonical Dataset 流動**，所以能自由接續。

```
api-connector ─▶ api-response-normalizer ─▶ tabular-profile
   (抓資料)          (正規化)                  (剖析品質)
                        │
                        ▼
                  data-transform ─▶ alert-evaluator
                   (業務轉換)          (告警)
                        │                 │
                        ▼                 │
                  chart-builder           │
                    (圖表)                │
                        └────────┬────────┘
                                 ▼
                          report-builder
                        (MD/HTML/PDF/CSV)
```

| skill | 消費（輸入） | 產出（輸出） | LLM 填的 spec |
|---|---|---|---|
| `api-connector` | request spec（URL/auth/分頁…） | 原始 JSON（`{"records":[…]}` 或回應原文） | request spec |
| `api-response-normalizer` | 原始 API/DB JSON | **Canonical Dataset** | mapping spec |
| `tabular-profile` | Canonical Dataset | 剖析報告 JSON（唯讀，不改資料） | —（直接執行） |
| `data-transform` | Canonical Dataset | **Canonical Dataset**（轉換後） | transform spec |
| `alert-evaluator` | Canonical Dataset | 告警報告 JSON | rule spec |
| `chart-builder` | Canonical Dataset | 圖檔（PNG / 互動 HTML） | chart spec |
| `report-builder` | 資料表 / 圖 / 告警（上游產出） | 報告（MD / HTML / PDF / CSV） | report spec |
| `skill-scaffold` | skill 名稱 / 既有 skill 資料夾 | 新 skill 骨架 / lint 結果 | —（開發者工具） |
| `csv-summary` | CSV 檔 | 摘要 JSON | —（最初範例） |

**接對資料集是關鍵**：`alert-evaluator` 與 `chart-builder` 都吃 Canonical Dataset，但要吃**哪一份**取決於你的意圖：
- 想對「每一筆原始訂單」告警（例如 `amount > 2000`）→ 接**正規化後的原始資料集**（有 `amount` 欄）。
- 想對「聚合後的結果」畫圖（例如各區 `net_total`）→ 接 **`data-transform` 的輸出**（有 `net_total`，但**已無** `amount`）。

換句話說：`data-transform` 的 aggregate 會改變欄位；把「amount 的條件」套到聚合後的資料上就會找不到 `amount`。
下一步該接哪份資料，由呼叫端（你的 langgraph 圖，或 prompt）明確指定。

## 一個 skill 的核心規則

1. **每個 skill 一個資料夾**，資料夾放在 `skills/` 底下。
2. **資料夾內一定要有一個 `SKILL.md`**，這是 skill 的進入點。
3. `SKILL.md` 開頭是 YAML frontmatter，至少包含 `name` 與 `description`：
   - `name`：小寫、連字號、對應資料夾名稱（≤ 64 字元）。
   - `description`：**用第三人稱描述「這個 skill 在做什麼、何時該用」**，這段字會被 Claude 用來判斷要不要載入這個 skill（≤ 1024 字元）。
4. 其他參考文件、腳本、資料等都放在同一個 skill 資料夾下，並在 `SKILL.md` 內用相對路徑指向它們。

## 漸進式揭露（Progressive Disclosure）

Skill 的設計原則是「需要時才載入」，分三層：

| 層級 | 內容 | 何時載入 |
|------|------|----------|
| 1 | frontmatter 的 `name` + `description` | 一律載入，用來判斷是否啟用 |
| 2 | `SKILL.md` 的正文 | 當 skill 被啟用時 |
| 3 | `references/`、`scripts/` 等檔案 | 當 `SKILL.md` 指示要用時，Claude 才去讀／執行 |

因此 `SKILL.md` 本文要精簡，把冗長的細節放到 `references/`，把可重複執行的邏輯放到 `scripts/`。

## 新增一個 skill 的步驟

1. 在 `skills/` 下建立資料夾，例如 `skills/my-skill/`。
2. 建立 `skills/my-skill/SKILL.md`，填好 frontmatter 與指示。
3. 需要參考資料就放進 `references/`，需要腳本就放進 `scripts/`。
4. 或用 `skill-scaffold` 一鍵生骨架：
   ```bash
   python skills/skill-scaffold/scripts/scaffold.py my-skill --description "第三人稱：做什麼+何時用" [--uses-core]
   ```
5. 參考既有範例：資料家族看 [`skills/data-transform/`](skills/data-transform/)，最小範例看 [`skills/csv-summary/`](skills/csv-summary/)。

## 驗收與測試

**一鍵總驗收**（跑所有 smoke + 對每個 skill 跑 lint）：
```bash
pip install jsonschema matplotlib      # 讓 smoke 覆蓋最完整（不裝也能跑，相關段落自動略過）
python run_all_checks.py
```

**單一 skill 的 smoke**：
```bash
python skills/<skill-name>/tests/run_smoke.py
```

**用 LLM 端到端觀察 skill 是否被觸發**（`test_skill_agent.py`）：
```bash
# 本地 ollama
python test_skill_agent.py --provider ollama --model qwen3.5:27b
# OpenAI
python test_skill_agent.py --provider openai --model gpt-4o --api-key sk-...
# OpenRouter（OpenAI 相容端點）
python test_skill_agent.py --provider openai --model "anthropic/claude-3.5-sonnet" \
    --base-url https://openrouter.ai/api/v1 --api-key sk-or-...
```
> 註：`test_skill_agent.py` 用「裸 LLM 迴圈」，多步驟編排的穩定度受模型能力影響；正式部署請用
> langgraph 等 orchestrator 以固定順序串接各 skill（node），不靠 LLM 自由決定下一步。

## 給 Claude 的架構原則（摘要）

- **LLM 填 spec、腳本執行**：確定性工作（算數/聚合/畫圖/排版）全在 scripts。
- **單一資料契約**：階段之間流動的資料用 Canonical Dataset（見 `docs/contracts/`）。
- **spec 先驗證再執行**：壞 spec 大聲失敗、可重試；參照不存在的欄位要報錯並列出可用欄位。
- **每個腳本可獨立 CLI 執行、可測**（附 `tests/run_smoke.py`）。
- **何時需要 `skill_core`**：會和其他 skill 交換表格資料的（資料家族）才依賴；無關的 skill 純 stdlib 即可。

完整藍圖與架構見 [`docs/roadmap.md`](docs/roadmap.md)。
