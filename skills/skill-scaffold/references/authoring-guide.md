# 撰寫 skill 指南

本專案的 skill 慣例與品質檢查清單。新增 skill 時照這份走。

## 資料夾結構

```
skills/<skill-name>/
├── SKILL.md            # 【必要】進入點：frontmatter + 指示
├── scripts/            # 可執行腳本（CLI，JSON 進/出）
├── references/         # 需要時才讀的參考文件、JSON Schema
├── assets/             # 保持空的；僅放「給 LLM 參考」的靜態素材（通常不需要）
└── tests/run_smoke.py  # 可獨立執行的最小驗證（fixture 內嵌在此檔）
```

**資料不放 skill 內**：模擬輸入資料放專案根 `tmp_data/`，跨 skill 中間檔放 `.agent_workspace/`，
smoke 的 fixture 內嵌在 `tests/run_smoke.py`（是測試碼，不是資料檔）。`references/*.schema.json` 屬規格、正常保留。

## description 撰寫檢查清單（最重要）

`description` 是 agent 判斷「要不要載入這個 skill」的唯一依據，也是未來 registry 的搜尋主欄位。

- [ ] **第三人稱**寫「做什麼」＋「何時該用」。
- [ ] 放進**觸發關鍵字**（使用者可能怎麼講這個需求）。
- [ ] 點出**輸入/輸出型別**（例如「吃 Canonical Dataset」「產出圖檔」）。
- [ ] 若常接在別的 skill 前後，寫出來（例如「通常接在 data-transform 之後」）。
- [ ] 長度 ≤ 1024 字。
- [ ] 避免只寫「處理資料」這種模糊描述——會導致該觸發時不觸發、不該觸發時亂觸發。

## 架構原則（資料家族 skill）

1. **LLM 填 spec、腳本執行**：確定性工作（算數/聚合/畫圖/排版）全在 scripts；LLM 只把需求翻成結構化 spec。
2. **單一資料契約**：階段間流動的資料用 Canonical Dataset（見 `docs/contracts/canonical-dataset.md`），才能組合。
3. **spec 先驗證再執行**：用 `skill_core.validate(spec, schema)`；壞 spec 大聲失敗、可重試，別默默算錯。
4. **參照不存在的欄位要報錯並列出可用欄位**（把錯誤變成給 LLM 的教學訊號）。
5. **腳本可獨立跑、可測**：CLI + JSON 進/出，附 fixture 與 `tests/run_smoke.py`。
6. **漸進式揭露**：SKILL.md 精簡，細節/schema/範式放 references/。

## 何時需要 skill_core

- **會和其他 skill 交換表格資料**（正規化/轉換/告警/畫圖/報告）→ 依賴 `skill_core`，用 Canonical Dataset。
- **與資料處理無關**（純文件、產程式碼、排版工具…）→ 不用碰 core，純 stdlib 即可。
- skill 之間**不直接互相 import**；共用邏輯（如運算式求值 `skill_core.eval_expr`）一律經 `skill_core`。

## 用 scaffold 起步

```bash
# 資料家族 skill（腳本含 skill_core 引入）
python scripts/scaffold.py my-skill --description "第三人稱：做什麼+何時用" --uses-core
# 純文件/工具型 skill
python scripts/scaffold.py my-doc-skill --description "..." --no-script
```

完成後用 lint 檢查：
```bash
python scripts/lint_skill.py skills/my-skill
```

## 未來：registry 前置

要上架團隊 registry 時，每個 skill 需要一份 manifest（`skill.yaml`：name/version(semver)/description/
dependencies/owner/tags）。屆時 scaffold 會一併產生 manifest、lint 會一併驗證。目前先保持
SKILL.md + 一致結構，這是 registry 的最小前提。
