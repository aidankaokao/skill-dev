# section 型別

report spec 的 `sections` 是**有序**的段落清單，依序渲染成報告。每個 section 有 `type`。
資料引用（table/alerts/image）可用**檔案路徑**（相對於 report spec 檔案的位置，或絕對路徑），
也可**內嵌**資料。

## heading — 標題
```json
{"type": "heading", "text": "區域銷售摘要", "level": 2}
```
`level` 1–6（預設 2）。

## text — 段落文字
```json
{"type": "text", "text": "本報告彙整各區域淨銷售額。"}
```

## table — 資料表
從 Canonical Dataset 渲染成表格。二選一：
```json
{"type": "table", "dataset": "/path/to/dataset.json", "caption": "各區淨銷售額", "columns": ["region", "net_total"], "limit": 20}
```
或內嵌：
```json
{"type": "table", "records": [{"region": "North", "net_total": 4220}], "schema": [...], "caption": "..."}
```
- `dataset`：Canonical Dataset 檔案路徑（通常是 data-transform 的輸出）。
- `columns`：只顯示這些欄（省略＝全部，依 schema 順序）。`limit`：只取前 N 列。

## metrics — 重點指標（KPI）
```json
{"type": "metrics", "caption": "重點指標",
 "items": [{"label": "總淨額", "value": 8055}, {"label": "區域數", "value": 4}]}
```

## alerts — 告警清單
從 alert-evaluator 的報告渲染。二選一：
```json
{"type": "alerts", "source": "/path/to/alert_report.json", "caption": "告警"}
```
或內嵌：
```json
{"type": "alerts", "alerts": [{"severity": "warning", "message": "金額異常：A006 = 2200"}], "caption": "告警"}
```
- `source`：alert-evaluator 輸出的報告檔（取其 `alerts`）。
- HTML 會依 severity（critical/warning/info）著色。

## image — 圖檔
```json
{"type": "image", "path": "/path/to/chart.png", "caption": "各區長條圖"}
```
- 通常是 chart-builder 的 PNG。HTML/PDF 會把圖以 base64 內嵌（自包含）；
  CSV 不含圖；圖檔不存在時會以文字標註而不中斷。

## 格式與 section 的相容性
| section | markdown | html | pdf | csv |
|---|---|---|---|---|
| heading/text | ✓ | ✓ | ✓ | 略 |
| table | ✓ | ✓ | ✓ | ✓ |
| metrics | ✓ | ✓ | ✓ | ✓ |
| alerts | ✓ | ✓（著色） | ✓ | 略 |
| image(PNG) | ✓（連結） | ✓（內嵌） | ✓（內嵌） | 略 |

> 互動式 plotly（HTML）目前不由本 skill 內嵌；若需要，改用 chart-builder 產生的 PNG，或後續擴充。
> PDF 走 HTML→PDF（weasyprint），中文字型依 HTML 的 CSS font-family。
