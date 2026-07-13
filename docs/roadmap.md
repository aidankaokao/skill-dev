# Skill 藍圖與架構建議（Roadmap）

> 本文件是 `skill-dev` 的 skill 開發藍圖與架構原則。這些 skill 依循 `SKILL.md`（漸進式揭露）模式，
> 放進 AI Agent 專案（langgraph / langchain）中於執行期載入使用。既有的 `skills/csv-summary/` 是種子範例。
> 狀態：藍圖已定案。**Phase 0（標準資料契約 + spec 慣例）已完成**——見 `core/` 與 `docs/contracts/`。其餘尚未建置。

## 背景

AI Agent 專案的常見流程：
**取得使用者數據（DB/API，格式各異，多為 API 回傳）→ 分析/告警 → 數據處理 → 生成報告（CSV/PDF/MD/HTML，部分含圖表）**。

核心痛點：曾嘗試建 agent 自動化這條鏈路但失敗，原因是「無法把**業務邏輯 + 數據處理邏輯 + 畫圖邏輯**結合」。本藍圖給出能解決此問題的架構原則、分層的 skill 清單，以及每個 skill 的職責、腳本與參考文件。

---

## 核心架構原則（為什麼這次不同）

上次失敗的根因：讓**一個 LLM/一個 agent 同時扛下**業務判斷、數值計算、圖表渲染。LLM 不擅長確定性計算，業務邏輯又被埋進 prompt 或一個巨大函式裡，三者一糾纏就崩。

**修正方向 = Spec 驅動、逐段拆解。** 六條原則貫穿每一個 skill：

1. **LLM 產生 spec，腳本執行 spec。** 所有確定性工作（算數、聚合、畫圖、排版）都在 scripts 裡跑，LLM 永遠不負責算數，只負責「把業務需求翻譯成一份結構化 spec」並串接各步驟。
2. **單一標準資料契約（canonical data contract）貫穿所有階段。** 各 skill 都讀寫同一種格式，階段之間才能自由組合。
3. **業務邏輯放在 spec + 參考文件，不放在 prompt 或硬編碼。** 不同客戶/不同 API 的差異 = 換一份 spec，而不是每次寫新程式。
4. **漸進式揭露。** `SKILL.md` 保持精簡；各 op 的細節、schema、業務範式放 `references/`，LLM 需要時才拉。
5. **每個腳本都能獨立執行與測試（CLI，JSON 進 / JSON 出）。** 不需要 LLM 也能單元測試確定性核心——這是上次很可能缺的一環，也是可靠度的關鍵。
6. **Spec 先驗證再執行（JSON Schema）。** LLM 產出的壞 spec 要「大聲失敗」可重試，而不是默默算出錯誤結果。

> 一句話：**agent 的工作是「填 spec、串流程」，不是「做計算、畫圖」。**

---

## Layer 0 — 標準資料契約與 spec 慣例（linchpin，最先定義）

這不是 skill，而是所有 skill 共用的「介面」。**沒有它，skill 無法組合。** 建議先凍結這份契約，再開始建任何 skill。

**Canonical Dataset（階段之間流動的資料）**：

```jsonc
{
  "records": [ {"col_a": ..., "col_b": ...}, ... ],   // 列式記錄（人類/LLM 易讀）
  "schema":  [ {"name":"col_a","dtype":"number","semantic":"currency","nullable":true}, ... ],
  "meta":    {"source":"api:xxx","rows":123,"generated_at":"<由外部帶入>"}
}
```

- `dtype`：number / text / datetime / bool。
- `semantic`：日期、金額、id、類別、百分比…（避免郵遞區號/電話/帶前導零 id 被當數字）。
- 每個 skill 的腳本都以此為輸入或輸出，中間產物存成 `.json`。

**Spec 慣例**：每個「LLM 要填的 spec」都有對應 JSON Schema，放在該 skill 的 `references/*-schema.md`；腳本執行前先驗證。

---

## Layer 1 — 核心鏈路 skill（四個痛點，逐段對應）

### 1. `api-response-normalizer` —— 痛點：API/DB 回傳正規化
- **職責**：把格式各異的 API/DB 回傳（巢狀 JSON、各種外層封包）→ 標準 Canonical Dataset + schema 報告。
- **LLM 填的 spec**：`mapping spec`（記錄陣列所在路徑 record path、欄位改名、型別/語意覆寫）。API 差異因此變成一份小 spec，不是每次寫新程式。
- **scripts**：`normalize.py`（依 record path 定位、巢狀展平為 dotted 欄位、套用改名/覆寫）、`infer_schema.py`（型別 + 語意型別推斷）。
- **references**：`envelope-patterns.md`（常見外層：`{data:[]}`、`{result:{items:[]}}`、分頁封包）、`semantic-types.md`（語意型別判斷啟發法）、`mapping-spec-schema.md`。

### 2. `data-transform` —— 痛點：業務邏輯的數據處理/轉換（**最高價值、最難**）
這是「業務邏輯與數據處理結合」的正解。
- **職責**：對 Canonical Dataset 套用**宣告式轉換**，確定性執行。
- **LLM 填的 spec**：`transform spec` = 一串 ops 管線：`filter` / `select` / `derive`（安全運算式的衍生欄位）/ `aggregate`（groupby + agg）/ `join` / `sort` / `pivot` / `window`（移動平均、排名）。LLM 把業務需求翻成 op 管線，腳本以固定、已測試的 op 函式庫執行。
- **scripts**：`transform.py`（小型確定性引擎，建議以 pandas 實作；含衍生欄位的**安全運算式求值器**，白名單函式）。
- **references**：`ops-reference.md`（每個 op 的 schema + 範例）、`expression-guide.md`（衍生欄位可用函式）、`recipes.md`（業務範式：月環比/YoY、移動平均、分組佔比、分組排名）、`transform-spec-schema.md`。
- **依賴備註**：pandas。

### 3. `alert-evaluator` —— 痛點：告警
- **職責**：依**告警規則**評估資料 → 結構化告警清單（severity、命中的列/指標、訊息）。
- **LLM 填的 spec**：`rule spec`（條件：指標 op 門檻，或對比 baseline；severity；訊息模板）。
- **scripts**：`evaluate_alerts.py`。
- **references**：`rule-types.md`（靜態門檻、環比/同比變化率、標準差離群、連續 N 期）、`severity-guide.md`、`rule-spec-schema.md`。
- **關係**：吃 `data-transform` 的輸出；概念上獨立，故拆為單獨 skill。

### 4. `chart-builder` —— 痛點：圖表生成（matplotlib + plotly 兩者）
- **職責**：吃 Canonical Dataset + `chart spec` → 渲染圖表。**畫圖與數據處理徹底解耦**，本 skill 從不做業務算數。
- **LLM 填的 spec**：`chart spec`（chart type、x/y/series encodings、標題、聚合方式、`backend`）。**單一抽象、雙後端**：`backend: matplotlib`（靜態 PNG，供 PDF/MD）或 `backend: plotly`（互動 HTML/JSON，供前端）——正好對應「兩者都要」。
- **scripts**：`render_chart.py`（依 `spec.backend` 分派到 matplotlib 或 plotly；輸出 PNG 或 HTML/JSON）。
- **references**：`chart-selection.md`（選圖啟發法：趨勢→折線、組成→堆疊柱/圓、比較→柱、分布→直方/箱型、關聯→散點；可對齊 `dataviz` 原則）、`chart-spec-schema.md`、`fonts-and-i18n.md`（**matplotlib 中文字型設定**，實務痛點）。

### 5. `report-builder` —— 痛點：報告組裝與輸出（MD/PDF/HTML/CSV 全部）
- **職責**：把敘述 + 表格 + 圖表 + 告警組裝成報告，輸出指定格式。
- **LLM 填的 spec**：`report spec` = 有序 sections（heading / markdown 文字 / 來自 dataset 的 table / 圖表引用 / 告警區塊）+ 目標格式清單。**單一文件模型 → 多渲染器。**
- **scripts**：`build_report.py`（組出標準報告文件模型）+ 各 renderer：markdown（原生）、html（md→html，內嵌 plotly）、pdf、csv（表格結構化匯出）。
- **references**：`report-spec-schema.md`、`format-matrix.md`（哪種 section 在哪種格式可行——互動 plotly 只在 HTML、靜態 PNG 在 PDF/MD）、`pdf-cjk.md`（PDF 中文字型/排版）。
- **PDF 引擎建議**：以 **HTML→PDF（weasyprint）** 為主線——中文字型用 CSS 處理、圖片內嵌容易、與 HTML renderer 共用一套版型；reportlab 為備選。

---

## Layer 2 — 支援型 skill

### 6. `tabular-profile`（由現有 `csv-summary` 演進而來）
- **職責**：對任何 Canonical Dataset 做品質/型別/分布剖析，讓 LLM 在「填 transform/chart spec 之前」先有情境認知，大幅提升可靠度。
- **作法**：把 `skills/csv-summary/scripts/summarize.py` 泛化為吃 Canonical Dataset（不只 CSV），保留為種子。

### 7. `api-connector`（與其他系統交互，優先序較低）
- **職責**：標準化對外 API 呼叫——auth、分頁、retry/backoff、rate-limit，輸出再交給 `api-response-normalizer`。
- **備註**：目前多半「已拿到 API 結果」，故列為選配、後期再視需要建。

---

## Layer 3 — 元技能 / 開發生產力

### 8. `skill-scaffold`（用 skill 來建 skill）
- **職責**：一鍵產生新 skill 骨架（含良好 frontmatter 的 `SKILL.md` 範本、`scripts/ references/ assets/`、以及「description 撰寫檢查表」）。
- **價值**：強制所有 skill 遵循一致慣例——這是**未來 registry 的前置條件**（統一的包結構才談得上上架/版本化）。
- **companion 想法**：`skill-lint`（驗證 frontmatter、description 長度、被引用檔案是否存在）；可併入本 skill。
- **排序理由**：宜在手工建過 1–2 個 skill、摸清形狀後再做，範本才會準。

---

## 建議建置順序

- **Phase 0（linchpin）✅ 已完成**：凍結 Layer 0 的**標準資料契約 + spec 慣例**（`core/skill_core/` + `docs/contracts/`）。這一步不做，後面全部無法組合。
- **Phase A（先打通一條薄的縱切，拿到端到端小勝）**：
  1. `api-response-normalizer` ✅ 已完成（`skills/api-response-normalizer/`）
  2. `tabular-profile` ✅ 已完成（`skills/tabular-profile/`；吃 Canonical Dataset，輸出剖析 + 品質警訊）
  3. `chart-builder` ✅ 已完成（`skills/chart-builder/`；chart spec 驅動，**matplotlib + plotly 雙後端**，bar/line/scatter/pie/histogram）
  → 縱切打通：raw → normalized → profiled → 一張圖。**Phase A 完成。**
- **Phase B（業務邏輯核心）✅ 完成**：
  4. `data-transform` ✅ 已完成（`skills/data-transform/`；宣告式 op 管線：filter/select/drop/rename/derive/aggregate/sort/limit/window，含安全運算式求值。join 待補）
  5. `alert-evaluator` ✅ 已完成（`skills/alert-evaluator/`；row 逐列門檻 + aggregate 整體指標，輸出 severity 分級告警）
  - 註：安全運算式求值器已提升至 `skill_core.expr`（`eval_expr`），data-transform 與 alert-evaluator 共用。
- **Phase C（交付）✅ 完成**：
  6. `report-builder` ✅ 已完成（`skills/report-builder/`；單一文件模型→多渲染器，輸出 MD/HTML/PDF/CSV；sections 引用上游的資料表/圖/告警）
  7. ~~為 `chart-builder` 補上 plotly 後端~~ ✅ 已於 Phase A 一併完成
- **Phase D（規模化/元技能）**：
  8. `skill-scaffold` + lint ✅ 已完成（`skills/skill-scaffold/`；scaffold.py 生骨架、lint_skill.py 檢查合規；純 stdlib、不依賴 core）
  9. `api-connector` ✅ 已完成（`skills/api-connector/`；auth/分頁(page/offset/cursor)/retry-backoff/限流，stdlib urllib，輸出交給 normalizer）

**藍圖全部 skill 已完成。**

---

## 執行期整合建議（如何在 langgraph/langchain 消費這些 skill）

- 一個 **loader** 掃描 `skills/`，只把各 skill 的 `name + description` 注入 system prompt / 作為工具中繼資料（第 1 層）。
- 提供 `read_skill(name)`（載入 `SKILL.md` 正文，第 2 層）與 `read_skill_file` / `run_command`（第 3 層）等工具。
- **更貼合 langgraph 的做法**：把每個 skill 的 scripts 包成 **tool / node**，`SKILL.md` 正文在該 skill「被啟用」時注入；transform/chart/report 各成一個 node，node 之間傳遞 Canonical Dataset 與各自的 spec。如此「填 spec 的 LLM 步驟」與「執行 spec 的確定性 node」在圖上就是分開的兩類節點，天然落實核心架構原則。

---

## 每個 skill 的驗證慣例

因為原則 5「腳本可獨立執行」，每個 skill 都應附帶：
- `scripts/` 內每支腳本支援 **CLI + JSON 進/出**，可不經 LLM 直接跑。
- 一組 **fixture**（`assets/` 放範例輸入 + 期望輸出）與最小 smoke test，確保確定性核心正確。
- 一份 **spec 的 JSON Schema**，執行前驗證。
- （可選）用一個 LLM harness 做「LLM 是否會正確觸發並填對 spec」的端到端測試——這正是驗證 `description` 與 SKILL.md 寫得好不好的地方。

---

## 附錄：團隊 Skill Registry（僅思考方向，暫不實作）

Idea：一個團隊平台，成員可**上傳（新建 skill）/ 更新（現有 skill 版本升級）/ 下載（依專案挑選 skill 包）**。

**前置條件（無論最終用什麼平台都要先有）**：
- 一份嚴格、可版本化的 **skill 包規格**：必備 `SKILL.md` + 一個 manifest（`skill.yaml`）含 `name / version(semver) / description / dependencies（pip 套件 + 依賴的其他 skill）/ owner / tags / 相容性`。
- 由 `skill-scaffold` + linter 於上架時強制驗證。
- **包格式**：一個 skill = 一個資料夾 → 可打包成帶版號的 tarball/zip（類比 npm/pip）。

**平台選項（由輕到重）**：
- **(a) Git 為底（最省）**：monorepo 或每 skill 一個 git repo，用 tag 當版本。「下載」= 一支小 CLI 把 `skill@version` 複製進專案的 `skills/`。無需伺服器，適合團隊第一版。
- **(b) 套件管理式（甜蜜點）**：把 tarball 發到 artifact store（S3/MinIO/GitHub Releases/私有 PyPI-like），一份 JSON index 列出可用 skill 與版本，CLI `skillpkg add data-transform@1.2.0` 解析依賴並安裝到 `skills/`。
- **(c) 完整平台 + UI（最重）**：Web app（上傳/瀏覽/版本/下載）+ 後端 API + DB（skills、versions、metadata、下載統計）+ 物件儲存 + auth。上傳 = 建立/新版本並伺服器端跑 linter 驗證；下載 = 解析依賴。

**建議路徑**：先做 (a)/(b) 的 **CLI + git 內的 JSON index**——價值在「版本化 + 易安裝」，UI 可稍後包在同一份 index 之上。**UI 是最後才做的東西，不是最先。**

**需一併規劃的橫切議題**：semver + changelog、依賴解析（skill→skill、skill→pip）、上架時的驗證/lint 閘門、**安全**（skill 內含可執行程式碼，需要 review/簽章/信任機制）、**可發現性**（`description` 同時是「執行期 agent 挑選 skill 的依據」與「registry 搜尋的主欄位」，兩處語意一致）。

**未來要動手時的第一個具體步驟**：凍結 skill manifest 規格 → 寫 linter → 寫「複製安裝」CLI。這三樣一到位，無論最終 UI 長怎樣，registry 的核心就成立了。
