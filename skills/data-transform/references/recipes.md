# 常見業務範式（把需求翻成 op 管線）

這裡示範怎麼把典型的業務問題，翻成 transform spec 的 `pipeline`。

## 各分組的總額（並排名、取前 N）
需求：各區域的淨銷售額，由大到小，取前 3。
```json
[
  {"op": "derive", "column": "net", "expr": "amount * (1 - discount_pct)"},
  {"op": "aggregate", "group_by": ["region"],
   "aggregations": [{"column": "net", "func": "sum", "as": "net_total"}]},
  {"op": "sort", "by": [{"column": "net_total", "order": "desc"}]},
  {"op": "limit", "n": 3}
]
```

## 佔比（每列佔其分組總額的百分比）
需求：每筆訂單金額佔該區域總額的比例。用 window `sum` 取分組總額，再 derive。
```json
[
  {"op": "window", "partition_by": ["region"], "function": "sum",
   "column": "amount", "as": "region_total"},
  {"op": "derive", "column": "share_pct",
   "expr": "round(amount / region_total * 100, 2)", "semantic": "percentage"}
]
```

## 環比變化率（相對前一期）
需求：依日期排序，算每日金額的環比變化率。
```json
[
  {"op": "window", "order_by": [{"column": "created_date", "order": "asc"}],
   "function": "pct_change", "column": "amount", "as": "mom_change"}
]
```

## 移動平均（平滑趨勢）
```json
[
  {"op": "window", "partition_by": ["region"],
   "order_by": [{"column": "created_date", "order": "asc"}],
   "function": "moving_avg", "column": "amount", "window": 3, "as": "amount_ma3"}
]
```

## 分組內排名
需求：各區域內，訂單金額由大到小的名次。
```json
[
  {"op": "window", "partition_by": ["region"],
   "order_by": [{"column": "amount", "order": "desc"}],
   "function": "rank", "as": "rank_in_region"}
]
```

## 分類/分箱（衍生類別欄）
需求：把金額分成高/中/低。
```json
[
  {"op": "derive", "column": "tier",
   "expr": "'高' if amount >= 1500 else ('中' if amount >= 800 else '低')",
   "semantic": "category"}
]
```

## 篩選 + 篩欄
```json
[
  {"op": "filter", "where": "paid == True and amount > 500"},
  {"op": "select", "columns": ["region", "amount", "created_date"]}
]
```

## 心法
- **改變粒度**（多列變一列）用 `aggregate`；**保留粒度、加一欄**用 `derive` 或 `window`。
- 「佔比 / 排名 / 環比 / 移動平均」這類「相對於一組其他列」的計算用 `window`。
- 先 `filter` 再 `aggregate` 通常比較有效率，也符合業務語意。
