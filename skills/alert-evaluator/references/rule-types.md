# 告警規則型別

rule spec 的 `rules` 是一組規則，每條規則有 `severity`（`info`/`warning`/`critical`）與一個
`scope`（`row` 或 `aggregate`，預設 `row`）。

## row：逐列條件（最常見）
對每一列評估 `when` 布林運算式，命中就產生一則告警。

```json
{"id": "high_amount", "severity": "warning", "scope": "row",
 "when": "amount > 2000",
 "message": "金額異常：{order_id} = {amount}"}
```
- `when`：運算式（語法同 data-transform 的運算式，含 dotted 欄名、白名單函式）。
- `message`：`{欄名}` 會被該列的值取代（支援 dotted，如 `{customer.tier}`）。

## aggregate：整體指標門檻
對整個資料集算一個指標，與 `threshold` 比較（`op`）成立就產生一則告警。

```json
{"id": "revenue_low", "severity": "critical", "scope": "aggregate",
 "metric": {"func": "sum", "column": "amount"}, "op": "<", "threshold": 10000,
 "message": "總銷售 {value} 低於門檻 {threshold}"}
```
或用「符合條件的列數」當指標：
```json
{"id": "too_many_unpaid", "severity": "warning", "scope": "aggregate",
 "count_where": "paid == False", "op": ">", "threshold": 2,
 "message": "未付款訂單數 {value} 超過 {threshold}"}
```
- `metric.func`：`sum`/`mean`/`min`/`max`/`median`/`count`（`count` 不需 column）。
- `count_where`：符合此條件的列數作為指標值。
- `op`：`> >= < <= == !=`；`{value}`＝指標值、`{threshold}`＝門檻。

## 對應到常見告警需求

| 需求 | 作法 |
|---|---|
| 靜態門檻（值 > X） | row + `when: "col > X"` |
| 變化率/環比超標 | 先用 `data-transform` 的 window `pct_change` 加一欄，再 row 判該欄 |
| 標準差離群 | 先用 `tabular-profile` 或 `data-transform` 算好 z-score/離群欄，再 row 判 |
| 連續 N 期異常 | 先用 `data-transform` 加旗標/計數欄，再 row 或 aggregate 判 |
| 整體指標超標 | aggregate + `metric`/`count_where` |

> 設計原則：**複雜的衍生（環比、離群、連續 N 期）交給 `data-transform` 先算成欄位，
> alert-evaluator 只做「門檻判斷」**。這樣每個 skill 各司其職、可組合。
