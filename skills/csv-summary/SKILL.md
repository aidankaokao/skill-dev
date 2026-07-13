---
name: csv-summary
description: 分析 CSV 檔案並產生統計摘要（欄位型別、缺漏值、數值分布、類別欄位的計數）。當使用者提供 CSV 檔、或詢問某個 CSV／表格資料的欄位概況、資料品質、基本統計時使用。
---

# CSV Summary

替一個 CSV 檔產生結構化的統計摘要，快速了解資料的樣貌與品質。

## 使用時機

- 使用者給了一個 `.csv` 檔，想知道「裡面有什麼」。
- 需要檢查資料品質（缺漏值、型別是否一致）。
- 需要每個欄位的基本統計（數值欄的 min/max/mean、類別欄的 top 值）。

## 步驟

1. 確認 CSV 檔案路徑。若使用者沒給，先詢問。
2. 執行摘要腳本：

   ```bash
   python scripts/summarize.py <csv 檔案路徑>
   ```

   腳本會輸出 JSON，內容包含：
   - `rows` / `columns`：資料筆數與欄位數
   - 每個欄位的 `dtype`、`missing`（缺漏數與比例）
   - 數值欄位的 `min` / `max` / `mean`
   - 類別欄位的 `top_values`（出現最多的前幾個值）

3. 把 JSON 轉成給人看的重點摘要：先講整體規模，再逐欄說明，最後點出資料品質問題（例如缺漏率高、型別混雜的欄位）。

## 注意事項

- 腳本只依賴 Python 標準函式庫（`csv`、`json`、`statistics`），不需要安裝 pandas。
- 若欄位很多（> 30），摘要時挑重點欄位說明，其餘可摘要帶過。
- 分隔符號、編碼等進階情況，見 [`references/csv-tips.md`](references/csv-tips.md)。
