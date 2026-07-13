# 認證與分頁

## 認證（auth）

金鑰**不要寫死在 spec**，用 `*_env` 由環境變數帶入。

```json
// Bearer token
{"type": "bearer", "token_env": "API_TOKEN"}
// Basic
{"type": "basic", "user_env": "API_USER", "pass_env": "API_PASS"}
// 自訂 header（如 API key）
{"type": "header", "name": "X-API-Key", "value_env": "API_KEY"}
```
環境變數不存在時腳本會報錯提醒。

## 重試與限流

```json
"retry": {"max": 3, "backoff": 0.5, "on_status": [429, 500, 502, 503, 504]},
"rate_limit": {"min_interval": 0.2}
```
- `retry.max`：最多嘗試次數（含首次）；第 n 次重試前等 `backoff * 2^(n-1)` 秒。
- 連線例外或 `on_status` 內的狀態碼會觸發重試；其他 4xx/5xx 會直接報錯。
- `rate_limit.min_interval`：兩次請求之間至少間隔幾秒。

## 分頁（pagination）

分頁時 **`record_path` 必填**（腳本要知道每頁的記錄陣列在哪，才能串接）。

```json
// 無分頁（單次）
{"type": "none"}

// 頁碼型：page=1,2,3...，某頁回傳空陣列即停
{"type": "page", "page_param": "page", "start": 1, "size_param": "per_page", "size": 100}

// 位移型：offset=0,100,200...
{"type": "offset", "offset_param": "offset", "size_param": "limit", "size": 100}

// 游標型：回應內含下一頁游標，帶回下次請求
{"type": "cursor", "cursor_path": "meta.next_cursor", "cursor_param": "cursor"}
```
- 所有型別都受 `max_pages`（預設 20）保護，避免無限翻頁。
- `page`/`offset`：某頁 `record_path` 取到空陣列即停止。
- `cursor`：回應的 `cursor_path` 取不到游標即停止。

## 輸出與下一步

- 有 `record_path`（或有分頁）→ 輸出 `{"records": [...跨頁串接...], "source", "pages_fetched", "record_count"}`。
  交給 `api-response-normalizer` 時，mapping spec 用 `record_path: "records"`。
- 無 `record_path`（單次）→ 直接輸出該次回應原文；交給 normalizer 依實際結構決定 `record_path`。

> 本 skill 只負責「把資料抓回來」；欄位攤平、型別/語意在 `api-response-normalizer` 處理。
