---
name: chart-builder
description: 從專案標準的 Canonical Dataset 畫圖表。透過一份 chart spec 指定圖型與 x/y/分組/聚合，支援 matplotlib（靜態 PNG，供 PDF/Markdown）與 plotly（互動 HTML，供前端）兩種後端。當使用者有一份資料集、需要產生長條圖/折線圖/散點圖/圓餅圖/直方圖時使用；通常接在 api-response-normalizer 或 data-transform 之後。
---

# Chart Builder

從一個 **Canonical Dataset** 畫出圖表。LLM 只負責填一份 **chart spec**（要畫什麼圖、用哪些欄位），
畫圖交給腳本。本 skill **不做業務計算**——複雜的衍生/聚合請先用 `data-transform`；這裡只做畫圖需要的輕量聚合。

## 輸入與產出

- 輸入：符合契約的 Canonical Dataset（`records` + `schema` + `meta`）。
- 產出：一個圖檔。`matplotlib` 後端 → PNG（適合嵌 PDF/Markdown）；`plotly` 後端 → 互動 HTML（適合前端）。

## 前置

- `matplotlib` 後端需 `pip install matplotlib`；`plotly` 後端需 `pip install plotly`。只用到哪個就裝哪個。
- 中文標籤若顯示成方框，見 [`references/fonts-and-i18n.md`](references/fonts-and-i18n.md)。

## 步驟

1. （建議）先用 `tabular-profile` 了解欄位型別與品質，再決定畫什麼、哪些欄位適合當維度。
2. 撰寫 **chart spec**（合法形狀見 [`references/chart-spec.schema.json`](references/chart-spec.schema.json)）。選圖與欄位的對應見 [`references/chart-selection.md`](references/chart-selection.md)。重點欄位：
   - `chart_type`：`bar` / `line` / `scatter` / `pie` / `donut` / `histogram` / `pareto` / `heatmap` / `radar` / `timeline`。
     （`donut`/`pareto`/`heatmap`/`radar`/`timeline` 僅 matplotlib 後端。）
   - `backend`：`matplotlib`（預設）或 `plotly`。
   - `x`：x 軸欄位（histogram 用它當數值欄、pie/donut 當標籤欄、heatmap 當欄維度、radar 當各軸、timeline 當時間欄）。
   - `y`：y 軸欄位，可單一或多欄（多欄＝多系列）；bar/line/scatter/pareto/radar 必填；pie/donut 選填；heatmap/timeline 的 y 是「另一個維度/泳道分類」。
   - `series`：依此欄的值拆成多個系列（分組著色）。
   - `value`：heatmap 的量值欄（x、y 為兩維度，value 為著色量值）。
   - `status`：timeline 的事件狀態欄（如 paid / state），用來為事件著色。
   - `aggregate`：`sum`/`mean`/`count`/`min`/`max`，把 y 依 x（與 series）分組聚合。
   - `title` / `x_label` / `y_label` / `sort` / `limit` / `bins`：選填。
   - `data_labels`：`true` 時在長條上方標數值（僅 bar / matplotlib）。

   **最小可用範例**（`spec_version` 與 `kind` 必填）：

   ```json
   {
     "spec_version": "1.0",
     "kind": "chart",
     "chart_type": "bar",
     "backend": "matplotlib",
     "x": "region",
     "y": "amount",
     "aggregate": "sum",
     "title": "各區域銷售額"
   }
   ```

3. 執行繪圖：

   ```bash
   python scripts/render_chart.py <canonical_dataset.json> --spec <chart.json> [--out out.png]
   ```

   若 spec 參照到不存在的欄位，腳本會**報錯並列出可用欄位**，據此修正。

## 注意事項

- 本 skill 由 LLM 填 spec、腳本渲染；圖型與欄位是否相配由 LLM 依 `chart-selection.md` 判斷。
- 需要先聚合成「每類一個值」的圖（bar/pie）記得設 `aggregate`，否則同一 x 有多筆時只會取到其一。
