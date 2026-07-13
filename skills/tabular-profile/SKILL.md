---
name: tabular-profile
description: 對專案標準的 Canonical Dataset 產生統計剖析，快速掌握資料規模、完整度、每欄型別/分布，並列出資料品質警訊（高缺漏、常數欄、疑似主鍵、離群值等）。當拿到一份資料集、在進行數據轉換或畫圖之前，需要先了解「資料長怎樣、品質如何、哪些欄能用」時使用；通常接在 api-response-normalizer 之後。
---

# Tabular Profile

對一個 **Canonical Dataset** 做剖析，產出一份給人與下游 skill 判讀的「資料體檢報告」。
本 skill 只做**唯讀分析**，不修改資料、不做業務計算。

## 使用時機

- 剛用 `api-response-normalizer` 拿到 Canonical Dataset，想先看清楚內容再動作。
- 在填 `data-transform` / `chart-builder` 的 spec 之前，需要知道：每欄型別/語意、缺漏率、數值分布、類別的 top 值、有沒有品質問題。

## 輸入

一個符合契約的 Canonical Dataset（`records` + `schema` + `meta`）。腳本會先驗證輸入是否合規。

## 步驟

1. 執行剖析：

   ```bash
   python scripts/profile.py <canonical_dataset.json> [--top N]
   ```

   輸出一段 JSON，結構見 [`references/profile-output.md`](references/profile-output.md)：
   - `shape` / `completeness` / `duplicate_rows`：整體規模、完整度、重複列數。
   - `columns[]`：每欄的 `count/missing/distinct` 加型別專屬統計（數值的 min/max/mean/median/std/離群數、日期的範圍、類別的 top 值、布林的真假數）。
   - `warnings[]`：資料品質警訊（見下）。

2. 把 JSON 轉成給人看的重點：先講整體（幾筆幾欄、完整度、有無重複），再逐欄點出重要發現，最後**特別強調 `warnings`**——它們直接影響下游能不能安全地轉換/畫圖。

## warnings 的意義（下游決策依據）

| type | 意義 | 對下游的提示 |
|---|---|---|
| `high_missing` | 缺漏率 ≥ 50% | 畫圖/計算前需先處理缺值 |
| `constant` | 只有單一值 | 無資訊量，通常可略過 |
| `unique_key` | 每列皆唯一 | 疑似主鍵，不適合當分組維度或數值分析 |
| `id_as_number` | 語意 id 但型別 number | 可能掉前導零，回頭在正規化時 override 成 text |
| `high_cardinality` | 高基數文字欄 | 不適合直接當類別維度畫圖 |
| `outliers` | 有超出 3σ 的值 | 可能是離群值或資料錯誤，畫圖前留意 |

## 注意事項

- 本 skill 是「分析型」，不需要 LLM 撰寫 spec；LLM 的工作是**執行腳本並判讀輸出**。
- 欄位很多時，摘要挑重點欄與所有 warnings 說明即可。
