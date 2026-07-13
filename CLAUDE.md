# skill-dev — 專案說明

這個專案用來開發與收藏各式各樣的 **Claude Skill**。除了 skill 本身之外，這個 repo 不包含其他應用程式。

## 慣例

- 所有 skill 都放在 `skills/<skill-name>/` 底下，一個 skill 一個資料夾。
- 每個資料夾**必須**有 `SKILL.md`，其餘 `scripts/`、`references/`、`assets/` 依需要建立。
- `SKILL.md` 的 frontmatter 至少要有 `name`（對應資料夾名稱）與 `description`。
- `description` 用第三人稱寫「做什麼 + 何時用」，因為它是 Claude 判斷要不要載入 skill 的依據。
- `SKILL.md` 本文保持精簡；冗長細節放 `references/`，可執行邏輯放 `scripts/`。
- 每個 skill 資料夾放一支 **`requirements.txt`** 宣告它自己的第三方 **PyPI** 依賴（沒有就放註解說明的空檔）。注意：`skill_core` 是本地共用庫、`jsonschema` 屬於 core，**兩者都不列入** skill 的 requirements.txt。目前只有 `chart-builder`（matplotlib/plotly）與 `report-builder`（weasyprint）有實際套件，其餘皆空。registry 會把這份讀進該 skill 的 `dependencies.pip`。

## 資料放哪裡（重要）

- **skill 資料夾內不放任何資料檔**。`assets/` 保持空的，或僅放「給 LLM 參考」的靜態素材（目前沒有這種需要）。
- **模擬 API 回傳/原始輸入資料** → 放專案根的 `tmp_data/`（可隨意增刪、換格式，用來測不同 API 格式）。
- **跨 skill 的中間產物** → 放專案根的 `.agent_workspace/`（共用工作區、scratch）。
- **自動化 smoke test 的 fixture** → **內嵌在該 `tests/run_smoke.py` 裡**（是測試碼，不是資料檔），確保測試自足、確定性。
- `references/` 內的 `*.schema.json` 是 schema（驗證用的規格），不算「資料」，正常保留。
- **Bundle 定義** → 放專案根的 `bundles/<name>/bundle.yaml`（策展群組清單，供 skill-registry 使用，見下方）。目前有 `bundles/data-pipeline/`。

## 執行程式

- **不要主動執行任何程式或腳本**（包含測試檔、`python`、`ollama` 等）。使用者會自己執行。
- 需要驗證時，只要把程式寫好，並說明執行方式即可，由使用者手動執行。

## 標準資料契約（Phase 0，已凍結）

- 各 skill 之間流動的資料一律使用 **Canonical Dataset**（`records` + `schema` + `meta`），定義見 `docs/contracts/canonical-dataset.md`、JSON Schema 在 `core/skill_core/schemas/`。
- LLM 產出的 spec 一律遵循 `docs/contracts/spec-conventions.md`，執行前用 `skill_core.validate` 驗證。
- skill 腳本共用核心套件 `skill_core`（`core/`）：`make_dataset` / `load` / `save` / `validate_dataset` / `validate` / `infer_dtype` / `infer_semantic`。
- 核心原則：**LLM 只填 spec、串流程；算數/聚合/畫圖/排版都在腳本裡跑。**

### 一個 skill 何時才需要 core（判準）

core 是**選用的共用庫，不是每個 skill 的必經之路**。判準：**這個 skill 會不會和其他 skill 交換「表格資料」？**
- **會**（數據家族：正規化 / 轉換 / 告警 / 畫圖 / 報告）→ 依賴 `skill_core`，用 Canonical Dataset 當輸入/輸出。
- **不會**（例如翻譯、產 commit message、大綱生成等與資料處理無關的 skill）→ **完全不用碰 core**，自帶 `SKILL.md` + 自己的 scripts 即可。
- `skill_core.validate`（spec 驗證）較通用，任何「LLM 填 spec、腳本執行」的 skill 都可選用，但仍非強制。
- core 不放在 `skills/` 內：它沒有 `SKILL.md`、agent 不會載入它；它是被 skill 腳本 import 的底層依賴，未來 registry 也把它當「共用依賴」而非一個 skill。

## 如何在 agent 專案中使用這些 skill（部署）

完整指南見 `docs/langgraph-integration.md`。核心觀念：

- **兩個模型角色要分清**：
  - **建置期＝Claude Code（強模型）**：給它「實際資料格式 + 需求 + 這些 skill」，由它設計 langgraph 圖、節點指令、每個來源的 mapping spec。一次性、每來源設計一次、之後重用。
  - **執行期＝部署 agent 裡配的 LLM（可能較弱）**：只在各節點「填 spec」，不決定流程。
- **消費方式**：langgraph 節點內**直接 import skill 的純函式**（`normalize()`/`run_pipeline()`/`build_chart()`/`evaluate()`/`build_document()`…），Canonical Dataset 以物件在 state 流動，**不用共用檔案**；圖/報告寫進 per-run 目錄。
- **把領域知識編碼進「節點指令」**，而非每次 prompt 手把手：分離關注點（transform 只聚合/衍生、保留所有分組；告警門檻歸 alert）、運算式語法規範、正確範例。**已驗證：這能把弱模型（gpt-4o-mini）從錯誤導正到與強模型（gpt-4.1）一致的正確結果，不用換模型。**
- **穩健度的槓桿**（由低成本到高）：清楚的節點指令 → 每個 op/spec 的乾淨錯誤訊息（loud-fail，當 LLM 的 retry 教學訊號）→ verify 節點（確定性健全性檢查、不過就退回重填）→ 換強模型。
- **導入新專案要帶**：`core/`（`pip install -e core`）＋ 用到的 `skills/<name>/`；pip 依賴 `jsonschema`/`matplotlib`/`plotly`/`weasyprint`。不用帶 `test_skill_agent.py`/`run_all_checks.py`/`tmp_data/`/`docs/`。

## Skill Registry（管理這些 skill 的 sibling 專案）

有一個獨立的 **skill 倉庫 app** 在 sibling 專案 `../skill-registry/`（不放進本 repo，因為本 repo 只放 skill）。它提供網頁界面：瀏覽 / 搜尋 / 上傳（含版本控制）/ 下載 / 測試（lint + smoke）skill 包。技術棧 FastAPI + React（glass-wave 風格），可用 Docker 部署（`docker-compose`）。

- **它從本 repo 讀什麼**：`skills/`（每個 skill）、`bundles/`（策展群組）、`core/`（下載 bundle 時夾帶一份，供 `pip install ./core`）。容器部署時這三個目錄以唯讀掛載進後端。
- **上架閘門**：沿用本 repo 的 `skills/skill-scaffold/scripts/lint_skill.py`（frontmatter / 引用檔案檢查）當 lint；smoke = 跑該 skill 的 `tests/run_smoke.py`。
- **Bundle**：資料家族（normalize→profile→transform→alert→chart→report + core）設計來組合使用，用 **bundle** 整包安裝才有意義。bundle 是**引用式**（`bundle.yaml` 只記成員 `name@version` + `include_core`，不複製）；下載時 registry 即時把成員該版本 + 一份 `core/` + 合併 `requirements.txt` + 安裝 README 組成一顆自足 tarball。個別 skill 仍可單獨瀏覽/下載。
- **core 不下放到各 skill**：同一 agent 行程 `import skill_core` 會撞名、契約也會漂移；自足性改在「下載包（bundle）」這層解決。
- 部署、API 契約、bundle 規格等細節見 `../skill-registry/README.md` 與 `../skill-registry/docs/`。

## 撰寫 SKILL.md 的重點

- 用祈使句、清楚的步驟。
- 指向其他檔案時用相對路徑，例如 `scripts/summarize.py`、`references/csv-tips.md`。
- 說明每個腳本怎麼執行、輸入輸出是什麼。

範例可參考 `skills/csv-summary/`。
