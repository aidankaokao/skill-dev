---
name: api-connector
description: 標準化地呼叫外部 REST API 把資料抓回來，處理認證（bearer/basic/api-key）、分頁（page/offset/cursor）、重試與退避、限流，輸出原始資料供 api-response-normalizer 正規化。當需要「從某個 API 端點取得資料」（尤其要翻頁、要帶金鑰、要重試）時使用；是資料鏈路最前端、接在 api-response-normalizer 之前。
---

# API Connector

依一份 **request spec** 呼叫外部 API，把資料抓回來。負責 auth / 分頁 / 重試 / 限流這些
「取得資料」的雜事；**不做欄位攤平與型別判斷**（那是下游 `api-response-normalizer` 的事）。

## 輸入與產出

- 輸入：一份 request spec（URL、method、auth、params、分頁、重試設定）。
- 產出：原始資料 JSON：
  - 有 `record_path`／分頁 → `{"records": [...跨頁串接...], "source", "pages_fetched", "record_count"}`。
  - 無 `record_path`（單次） → 直接輸出該次 API 回應原文。

## 前置

- 只依賴標準函式庫（`urllib`）；不需安裝 `requests`。
- 金鑰用環境變數帶入（見 auth 說明），不要寫死在 spec。

## 步驟

1. 撰寫 request spec。auth、分頁、重試、限流的寫法見
   [`references/auth-and-pagination.md`](references/auth-and-pagination.md)，合法形狀見
   [`references/request-spec.schema.json`](references/request-spec.schema.json)。
2. 抓取：
   ```bash
   python scripts/fetch_api.py --spec <request.json> --out out.json
   ```
3. 把 `out.json` 交給 `api-response-normalizer` 正規化成 Canonical Dataset
   （若輸出是 `{"records": [...]}`，normalizer 的 mapping spec 用 `record_path: "records"`）。

**最小可用範例**（`spec_version` 與 `kind` 必填；分頁時 `record_path` 必填）：

```json
{
  "spec_version": "1.0",
  "kind": "request",
  "method": "GET",
  "url": "https://api.example.com/orders",
  "auth": {"type": "bearer", "token_env": "API_TOKEN"},
  "params": {"status": "paid"},
  "record_path": "data.items",
  "pagination": {"type": "page", "page_param": "page", "start": 1},
  "retry": {"max": 3, "backoff": 0.5},
  "max_pages": 20
}
```

## 注意事項

- 分頁一律受 `max_pages`（預設 20）保護，避免無限翻頁。
- 連線錯誤或 `retry.on_status` 內的狀態碼會重試；其他 4xx/5xx 直接報錯。
- 本 skill 會實際連網；請確認 URL 與金鑰正確。多頁資料請先在這裡抓齊再交給 normalizer。
