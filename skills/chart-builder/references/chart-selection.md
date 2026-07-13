# 選圖指南（資料形狀 → 圖型）

依「想表達什麼 + 欄位型別」選圖型，並填對應的 spec 欄位。

## 圖型對照表

| 想表達 | `chart_type` | `x` | `y` | 其他必要/常用欄位 | 後端 |
|---|---|---|---|---|---|
| 類別間比較 | `bar` | 類別欄 | 數值欄（可多欄） | `series`（分組著色）、`aggregate`、`data_labels` | mpl / plotly |
| 隨時間的趨勢 | `line` | 時間/序列欄 | 數值欄（可多欄） | `series`（多條線）、`aggregate` | mpl / plotly |
| 兩數值的關聯 | `scatter` | 數值欄 | 數值欄 | `series`（分組著色） | mpl / plotly |
| 組成佔比（圓餅） | `pie` | 類別欄（標籤） | 數值欄（省略＝計數） | `aggregate`、`sort`、`limit` | mpl / plotly |
| 組成佔比（甜甜圈） | `donut` | 類別欄（標籤） | 數值欄（省略＝計數） | 同 `pie` | **mpl** |
| 單一數值的分布 | `histogram` | 數值欄 | —（不需要） | `bins` | mpl / plotly |
| 少數項目佔多數（80/20） | `pareto` | 類別欄 | 數值欄 | `aggregate`、`data_labels`（自動降序＋累積%＋80%線） | **mpl** |
| 兩維度交叉的量值 | `heatmap` | 維度A（欄） | 維度B（列） | **`value`**（著色的量值欄）、`aggregate` | **mpl** |
| 多面向的輪廓比較 | `radar` | 各軸（類別欄） | 數值欄 | `series`（多個輪廓）、`aggregate` | **mpl** |
| 事件/狀態隨時間 | `timeline` | 時間欄 | 泳道（類別欄） | **`status`**（依此欄著色，如 paid/state） | **mpl** |

> 標 **mpl** 的圖型目前僅 matplotlib 後端；用 `backend: plotly` 會收到明確錯誤。

## 判斷要點

- **x 是類別、想比較大小** → `bar`；多筆同類別記得 `aggregate`。多維度比較用 `series` 分組。
- **x 是日期、看走勢** → `line`；不同群組多條線用 `series`（例如各區域的每日銷售）。
- **看兩個數值有沒有相關** → `scatter`。
- **看比例/佔比** → `pie` / `donut`（類別數建議 ≤ 6，太多改 `bar`）。
- **看一欄數值怎麼分布** → `histogram`。
- **找「關鍵少數」**（哪幾項貢獻了大部分）→ `pareto`（自動降序＋累積百分比＋80% 參考線）。
- **看兩個維度交叉下的量值強弱**（如 區域 × 品類 的營收）→ `heatmap`（x、y 是兩個維度，`value` 是量值）。
- **比較幾個對象在多個面向上的輪廓**（如各會員等級在各品類的表現）→ `radar`（`x` 是各面向、`series` 是各對象）。
- **看事件/狀態在時間上的分布**（如各區域訂單依付款狀態）→ `timeline`（`x` 時間、`y` 泳道、`status` 著色）。

## 與 tabular-profile 的搭配

先看 profile 的 `warnings` 再選欄位：
- `unique_key`（每列唯一）→ 不要當 x / 分組維度。
- `high_cardinality`（高基數文字）→ 不適合當類別維度（bar/pie/heatmap 會爆炸），先在 `data-transform` 聚合。
- `high_missing`（高缺漏）→ 畫前先處理缺值，否則圖會有洞。
- 數值欄的 `outliers` → 散點/直方圖/熱力圖色階會被拉伸，留意。

## 後端選擇

- 圖要放進 **PDF / Markdown 報告** → `matplotlib`（靜態 PNG）。
- 圖要放進 **網頁 / 需要互動（hover、縮放）** → `plotly`（互動 HTML；目前僅 bar/line/scatter/pie/histogram）。
