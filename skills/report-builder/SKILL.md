---
name: report-builder
description: 把分析結果、資料表、圖表與告警組裝成一份報告，輸出 Markdown / HTML / PDF / CSV。以宣告式 report spec（有序 sections + 目標格式）驅動，單一文件模型渲染成多種格式。當需要「產出給人看的報告／交付文件」——彙整 data-transform 的資料表、chart-builder 的圖、alert-evaluator 的告警成一份文件時使用；通常是資料鏈路的最後一棒。
---

# Report Builder

把前面各 skill 的產出（資料表、圖、告警）與敘述文字，依一份 **report spec** 組裝成報告，
輸出多種格式。核心是**單一文件模型 → 多渲染器**：同一份 sections 可同時出 MD/HTML/PDF/CSV。

## 輸入與產出

- 輸入：一份 report spec（描述 sections 與目標格式）；sections 可引用其他 skill 的輸出檔（資料集 / 圖 PNG / 告警報告）。
- 產出：`<basename>.md` / `.html` / `.pdf` / `.csv`（依 `formats`）。

## 前置

- Markdown / HTML / CSV 只需標準函式庫。
- PDF 需 `pip install weasyprint`（走 HTML→PDF）。

## 步驟

1. 準備好要放進報告的素材（通常是上游產出，放在共用工作區）：
   - 資料表：`data-transform` 輸出的 Canonical Dataset。
   - 圖：`chart-builder` 輸出的 PNG。
   - 告警：`alert-evaluator` 輸出的報告 JSON。
2. 撰寫 report spec：有序的 `sections` + `formats`。section 型別與引用方式見
   [`references/section-types.md`](references/section-types.md)，合法形狀見
   [`references/report-spec.schema.json`](references/report-spec.schema.json)。
3. 產出報告：
   ```bash
   python scripts/build_report.py --spec <report.json> [--out-dir DIR] [--basename report]
   ```
   section 中的相對路徑相對於 **report spec 檔案所在目錄**解析（絕對路徑照用）。

## section 型別（速覽）

`heading`、`text`、`table`（Canonical Dataset）、`metrics`（KPI）、`alerts`（alert-evaluator 報告）、`image`（PNG）。

**最小可用範例**（`spec_version` 與 `kind` 必填）：

```json
{
  "spec_version": "1.0",
  "kind": "report",
  "title": "區域銷售摘要",
  "formats": ["markdown", "html"],
  "sections": [
    {"type": "heading", "text": "各區淨銷售額", "level": 2},
    {"type": "table", "dataset": "/abs/or/relative/transformed.json", "caption": "各區淨銷售額"},
    {"type": "image", "path": "/abs/or/relative/chart.png", "caption": "長條圖"},
    {"type": "alerts", "source": "/abs/or/relative/alerts.json", "caption": "告警"}
  ]
}
```

## 注意事項

- 資料引用路徑相對於 **spec 檔案**；跨 skill 串接時建議把上游產出與 spec 放在同一個工作區、或用絕對路徑。
- 圖檔不存在不會中斷，會以文字標註。
- CSV 只匯出 table 與 metrics（圖與告警略過）。
- 本 skill 只做「排版組裝」；要放什麼、算什麼由上游 skill 決定。
