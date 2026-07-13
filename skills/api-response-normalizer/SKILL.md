---
name: api-response-normalizer
description: 把格式各異的 API/DB 回傳（巢狀 JSON、各種外層封包/分頁結構）正規化成專案標準的 Canonical Dataset（records + schema + meta），供下游分析、轉換、畫圖、報告使用。當使用者提供一段 API 回應、資料庫查詢結果或巢狀 JSON，需要先「攤平、抽出記錄陣列、統一成表格」時使用。
---

# API Response Normalizer

把來源各異的原始回傳，透過一份 **mapping spec**，正規化成標準的 **Canonical Dataset**。
本 skill 只做「結構整形」，不做業務計算——算數與聚合是下游 `data-transform` 的事。

## 產出

一個符合契約的 Canonical Dataset（`records` + `schema` + `meta`）。契約見專案的
`docs/contracts/canonical-dataset.md`；驗證由 `skill_core` 完成。

## 前置

需要能 import `skill_core`（`pip install -e core`，或在本 repo 內腳本會自動尋找 `core/`）。

## 步驟

1. **探測結構、找出記錄陣列的位置**（決定 `record_path`）：

   ```bash
   python scripts/inspect_response.py <原始回傳.json>
   ```

   會列出 `record_path_candidates`（哪些路徑底下是「物件陣列」）與各自的 `sample_keys`。
   常見外層封包對照見 [`references/envelope-patterns.md`](references/envelope-patterns.md)。

2. **撰寫 mapping spec**（一份 JSON）。合法形狀見
   [`references/mapping-spec.schema.json`](references/mapping-spec.schema.json)，欄位重點：
   - `record_path`：記錄陣列的 dot 路徑（例 `data.items`；`""` 或 `"$"` = 根就是陣列）。
   - `flatten`：是否把巢狀物件攤平成 dotted 欄位（如 `customer.name`），預設 `true`。
   - `rename` / `select` / `drop`：欄位改名、保留、移除。**一律使用「攤平後」的欄位名**（例如是 `customer.name`，不是 `customer`）。
     - **想保留全部欄位就直接省略 `select`**（最省事、最不易錯）；只有要縮減欄位時才用 `select`。
     - `select` 或 `rename` 若寫到不存在的欄位，腳本會**報錯並列出攤平後的真實欄名**，據此修正即可。
   - `overrides`：覆寫某欄的 `dtype` / `semantic`。**帶前導零的 id、電話、郵遞區號要在這裡標成 `text` + 對應 semantic**，避免被當數字。判斷見 [`references/semantic-types.md`](references/semantic-types.md)。
   - `source`：寫進 `meta.source`。

   **最小可用範例**（`spec_version` 與 `kind` 為必填，務必包含）：

   ```json
   {
     "spec_version": "1.0",
     "kind": "mapping",
     "record_path": "data.items",
     "overrides": { "id": { "dtype": "text", "semantic": "id" } }
   }
   ```

   完整欄位與規則見 [`references/mapping-spec.schema.json`](references/mapping-spec.schema.json)。

3. **執行正規化**：

   ```bash
   python scripts/normalize.py <原始回傳.json> --spec <mapping.json> [--out out.json] [--generated-at <ISO 時間戳>]
   ```

   腳本會：驗證 mapping spec → 依 `record_path` 取出陣列 → 攤平/改名/篩選 → 用 `skill_core`
   推斷 schema → 套用 overrides → **驗證輸出符合 Canonical Dataset 契約**。省略 `--out` 則印到 stdout。

4. 把產出的 Canonical Dataset 交給下游 skill（`tabular-profile` / `data-transform` / …）。

## 注意事項

- 攤平只處理巢狀「物件」；巢狀「陣列」會原樣保留為該欄的值（表格化的取捨）。
- 若一筆記錄不是物件（例如純量陣列），會被包成 `{"value": ...}`。
- `record_path` 只走物件路徑（dot path），不索引陣列；主記錄陣列幾乎都能用純物件路徑到達。
- spec 驗證失敗會列出每個錯誤位置，據此修正 spec 後重跑。
