# ops 參考

transform spec 的 `pipeline` 是一串 op，**依序**作用在資料上（前一個 op 的輸出是後一個的輸入）。
每個 op 是一個物件，必有 `op` 欄位。以下列出每個 op 的欄位。

## filter — 依條件留下列
```json
{"op": "filter", "where": "amount > 1000 and region == 'North'"}
```
- `where`：布林運算式（見 [`expression-guide.md`](expression-guide.md)）。結果為真的列才保留。

## select — 只保留指定欄位
```json
{"op": "select", "columns": ["region", "amount"]}
```

## drop — 移除指定欄位
```json
{"op": "drop", "columns": ["tags"]}
```

## rename — 改欄名
```json
{"op": "rename", "rename": {"amount": "sales"}}
```

## derive — 由運算式新增/覆寫一欄
```json
{"op": "derive", "column": "net", "expr": "amount * (1 - discount_pct)", "semantic": "currency"}
```
- `expr`：運算式（見 expression-guide.md）。`semantic` 選填（否則自動推斷）。

## aggregate — 分組聚合（改變粒度）
```json
{"op": "aggregate",
 "group_by": ["region"],
 "aggregations": [
   {"column": "net", "func": "sum", "as": "net_total"},
   {"func": "count", "as": "orders"}
 ]}
```
- `group_by`：分組欄位（空陣列＝全表一組，算總計）。
- `aggregations[]`：每項 `func` + `as`（輸出欄名）；除 `count` 外都需 `column`。
- `func`：`sum` / `mean` / `min` / `max` / `median` / `count` / `nunique` / `first` / `last`。

## sort — 排序
```json
{"op": "sort", "by": [{"column": "net_total", "order": "desc"}]}
```
- `by[]`：多鍵依序；`order` 為 `asc`（預設）或 `desc`。

## limit — 取前 N 列
```json
{"op": "limit", "n": 10}
```
常接在 `sort` 之後做 Top-N。

## window — 分組視窗計算（不改變列數，新增一欄）
```json
{"op": "window",
 "partition_by": ["region"],
 "order_by": [{"column": "created_date", "order": "asc"}],
 "function": "moving_avg", "column": "amount", "window": 3, "as": "amount_ma3"}
```
- `partition_by`：分組（省略＝整表一組）。
- `order_by`：組內排序（moving_avg / cumsum / lag / pct_change / rank 需要）。
- `function`：
  - `row_number`：組內序號（1..n）。
  - `rank`：依 `order_by` 第一欄值排名（同值同名次）。
  - `cumsum`：`column` 的累加。
  - `sum`：`column` 的組內總和，廣播到組內每列（常用於算佔比）。
  - `moving_avg`：`column` 的移動平均，視窗大小 `window`（預設 3）。
  - `lag`：取組內前 `offset`（預設 1）列的 `column` 值。
  - `pct_change`：`column` 相對前 `offset` 列的變化率（環比）。
- `as`：輸出欄名。

## 備註
- `join`（多資料集合併）尚未實作，為後續擴充項目。
- 每個 op 若參照到不存在的欄位，引擎會報錯並列出可用欄位。
