# 語意型別與 overrides 指南

`normalize.py` 會用 `skill_core` 自動推斷每欄的 `dtype`（number/text/datetime/bool）與
`semantic`（date/currency/id/…）。推斷不準時，用 mapping spec 的 `overrides` 修正。

## 自動推斷會怎麼判

- `dtype`：看值長什麼樣（全是數字→number、全是可解析日期→datetime、布林→bool，否則 text）。
- `semantic`：先看欄位名稱關鍵字（含中英），否則由 dtype 回退（number→quantity、datetime→datetime…）。

## 必須用 overrides 修正的常見情況

| 情況 | 問題 | override 建議 |
|---|---|---|
| 帶前導零的 id（`"0007"`） | 被判為 `number`，當數字會掉前導零 | `{"dtype":"text","semantic":"id"}` |
| 電話號碼 | 同上，且不該做算數 | `{"dtype":"text","semantic":"phone"}` |
| 郵遞區號 | 同上 | `{"dtype":"text","semantic":"id"}` |
| 金額但欄名沒關鍵字（如 `val`） | semantic 落到 quantity | `{"semantic":"currency"}` |
| 百分比存成 0–1 或 0–100 | semantic 可能沒抓到 | `{"semantic":"percentage"}` |
| 類別碼是數字（如狀態 `1/2/3`） | 被判為 number | `{"dtype":"text","semantic":"category"}` |
| 時間戳是 epoch 整數 | 被判為 number | 交給 `data-transform` 轉成日期，或先 `{"semantic":"datetime"}` 標記 |

## 原則

- `dtype` 決定「怎麼解析/計算」，`semantic` 決定「下游怎麼用」（畫什麼圖、要不要當金額格式化）。
- **寧可標對 semantic**：它是後續 `chart-builder`、`report-builder` 選擇呈現方式的依據。
- 語意型別是開放字彙，可用契約建議的：`date/datetime/currency/percentage/id/category/email/url/phone/boolean/quantity/text`，也可自訂。
