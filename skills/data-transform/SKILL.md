---
name: data-transform
description: 對專案標準的 Canonical Dataset 套用業務邏輯的數據轉換：篩選、衍生欄位、分組聚合、排序、Top-N、視窗計算（移動平均、環比、排名、佔比）等。LLM 把業務需求翻成一串宣告式的 op 管線（transform spec），腳本確定性執行。當需要「依業務規則處理／計算資料」——例如算各分組總額、環比、佔比、Top-N、衍生指標、分類分箱時使用；通常接在 api-response-normalizer 之後、chart-builder/report-builder 之前。
---

# Data Transform

把業務需求翻成一串**宣告式 op 管線**，對 Canonical Dataset 做確定性轉換。
這是「業務邏輯 + 數據處理」的核心：**LLM 只負責把需求拆成 op 管線（填 spec），所有計算在腳本裡跑**，
不由 LLM 心算，避免出錯。

## 輸入與產出

- 輸入／輸出都是符合契約的 Canonical Dataset（`records` + `schema` + `meta`）。
- 因為輸出仍是 Canonical Dataset，可直接再接 `tabular-profile` / `chart-builder` / `report-builder`。

## 步驟

1. （建議）先用 `tabular-profile` 確認欄位型別/語意與品質，再決定怎麼轉。
2. 把業務需求**拆解成一串 op**，寫成 transform spec 的 `pipeline`。
   - 每個 op 的欄位見 [`references/ops-reference.md`](references/ops-reference.md)。
   - 運算式（filter 的 `where`、derive 的 `expr`）語法見 [`references/expression-guide.md`](references/expression-guide.md)。
   - 常見業務範式（總額/佔比/環比/移動平均/排名/分箱）見 [`references/recipes.md`](references/recipes.md)。
   - 合法形狀見 [`references/transform-spec.schema.json`](references/transform-spec.schema.json)。
3. 執行轉換：
   ```bash
   python scripts/transform.py <canonical_dataset.json> --spec <transform.json> [--out out.json]
   ```
   腳本會驗證 spec、依序執行每個 op、並**驗證輸出仍符合 Canonical Dataset 契約**。

## 支援的 op（速覽）

`filter`（依條件留列）、`select`/`drop`（挑/去欄）、`rename`、`derive`（衍生欄位）、
`aggregate`（分組聚合，改變粒度）、`sort`、`limit`（Top-N）、
`window`（分組視窗：`row_number`/`rank`/`cumsum`/`sum`/`moving_avg`/`lag`/`pct_change`）。

**最小可用範例**（`spec_version` 與 `kind` 必填）：

```json
{
  "spec_version": "1.0",
  "kind": "transform",
  "pipeline": [
    {"op": "derive", "column": "net", "expr": "amount * (1 - discount_pct)"},
    {"op": "aggregate", "group_by": ["region"],
     "aggregations": [{"column": "net", "func": "sum", "as": "net_total"}]},
    {"op": "sort", "by": [{"column": "net_total", "order": "desc"}]}
  ]
}
```

## 注意事項

- **改變粒度**（多列→一列）用 `aggregate`；**保留粒度、加一欄**用 `derive`/`window`。
- 「相對於一組其他列」的計算（佔比、排名、環比、移動平均）用 `window`。
- op 若參照到不存在的欄位、或 spec 缺必要欄位，腳本會**報錯並指出問題**，據此修正後重跑。
- 本 skill **只做確定性計算**；語意判斷（要算什麼）由 LLM 依業務需求決定並反映在 spec 上。
- `join`（多資料集合併）尚未實作，為後續擴充。
