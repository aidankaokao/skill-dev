# 運算式指南（filter 的 where、derive 的 expr）

運算式在**每一列**上求值，可引用該列的欄位。求值是安全沙箱（只允許下列語法與白名單函式，
不能存取檔案、匯入模組或呼叫任意函式）。

## 引用欄位
- 直接用欄名：`amount`、`region`。
- 欄名含點號（dotted，如攤平後的 `customer.tier`）可直接寫 `customer.tier`，或用 `col('customer.tier')`。
- 欄名有空白或特殊字元時，一律用 `col('欄位名')`。

## 運算子
- 算術：`+ - * / // % **`
- 比較：`== != < <= > >=`
- 布林：`and` / `or` / `not`
- 三元：`a if 條件 else b`

## 白名單函式
`abs, min, max, round, len, str, int, float, lower, upper, coalesce, contains, startswith, endswith, is_null`
- `coalesce(a, b, ...)`：回傳第一個非空值。
- `contains(s, sub)` / `startswith(s, p)` / `endswith(s, p)`：字串判斷。
- `is_null(x)`：是否為空值（None 或空字串）。

## 缺值（None）行為
- 參與算術會得到 `None`（例如 `amount * 2` 當 `amount` 為 None → None）。
- 大小比較（`<` 等）遇到 None 視為不成立（該列在 filter 中被排除）。
- 除以 0 會得到 `None`（不會炸掉）。

## 範例
```text
amount > 1000
region == 'North' and paid == True
amount * (1 - discount_pct)
coalesce(amount, 0)
'高' if amount >= 1000 else '低'
lower(customer.tier) == 'gold'
contains(region, 'North')
```
