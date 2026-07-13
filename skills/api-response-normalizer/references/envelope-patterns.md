# 常見 API 回傳外層封包對照

用 `inspect_response.py` 找出記錄陣列的位置後，對照下表決定 `record_path`。

| 回傳形狀（外層） | 記錄陣列位置 | `record_path` |
|---|---|---|
| `[ {...}, {...} ]` | 根就是陣列 | `""` 或 `"$"` |
| `{ "data": [ {...} ] }` | `data` | `data` |
| `{ "data": { "items": [ {...} ] } }` | `data.items` | `data.items` |
| `{ "result": { "records": [ {...} ] } }` | `result.records` | `result.records` |
| `{ "items": [...], "paging": {...} }` | `items` | `items` |
| `{ "code": 0, "data": { "list": [...] } }` | `data.list` | `data.list` |
| `{ "response": { "docs": [...] } }`（搜尋類） | `response.docs` | `response.docs` |

## 分頁（pagination）

- 分頁資訊（`page` / `total` / `next` / `cursor`）通常在**與記錄陣列同層或外層**的欄位，正規化時**不需要**它們——`record_path` 只指向記錄陣列即可。
- 若資料橫跨多頁，先在**呼叫端**把各頁的記錄陣列串起來成單一陣列（或單一 `{data:[...]}`）再交給本 skill；本 skill 不負責翻頁。

## 判斷技巧

- `inspect_response.py` 的 `record_path_candidates` 會依陣列長度由大到小排序；**最長的物件陣列通常就是主記錄集**。
- 若有多個候選（例如 `data.items` 與每筆底下的 `tags`），選「代表一筆業務記錄」的那個，通常是**較外層、較長**的那一個。
- 巢狀在陣列元素裡的子陣列（如每筆訂單的明細 `lines`）不會出現在候選（本工具只回報物件路徑）；那類「一對多」展開屬於 `data-transform` 的 join/explode 範疇，不在本 skill。
