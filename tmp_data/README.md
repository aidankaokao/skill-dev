# tmp_data —— 模擬多個 API 的原始回傳（手動 / agent 測試用）

這裡放**假定為不同外部 API 回傳的原始資料**，格式刻意各不相同，用來測 `api-response-normalizer`
是否能吃各種形狀，以及跑 langgraph agent（`test_skill_agent.py`）從原始資料一路到報表。

> **skill 資料夾內不放任何資料**。這些檔可隨意增刪、改格式。它們**不被自動化 smoke 使用**
> （smoke 的 fixture 內嵌在各 `tests/run_smoke.py`）。

## 各檔案格式（含建議的 `record_path`）

| 檔案 | 領域 | 形狀 | `record_path` | 特別之處（測點） |
|---|---|---|---|---|
| `sales_events_nested.json` | 銷售事件 | `{data:{results:[…]}}` | `data.results` | 巢狀 customer/product/metrics；custId 前導零；含時間；cost 有 null |
| `daily_traffic_flat.json` | 每日流量 | 根層陣列（扁平） | `""` 或 `"$"` | 時間序列，適合折線/移動平均 |
| `crm_customers_jsonapi.json` | 客戶（JSON:API） | `{data:[{id, attributes:{…}}]}` | `data` | id 在外層、欄位在 `attributes` 底下；lifetimeValue/tier/region |
| `iot_readings_wrapped.json` | IoT 感測 | `{payload:{deviceReadings:[…]}}` | `payload.deviceReadings` | 日期 `YYYY-MM-DD HH:MM:SS`；布林 `alarm`；同 sensor 多筆（時間序） |
| `finance_txns_graphql.json` | 財務交易（GraphQL） | `{data:{transactions:{edges:[{node:{…}}]}}}` | `data.transactions.edges` | 每筆包在 `node` 底下（攤平後 `node.amount` 等，可再 rename）；ISO 時間帶 Z |

## 每份資料適合做的分析（給 agent 或你參考）

- **sales_events_nested**：各 region×channel 營收（分組長條）、各品類佔比（donut）、依月趨勢（line）、高額訂單告警。
- **daily_traffic_flat**：每日營收折線 + 3 日移動平均、轉換率（signups/sessions）、bounceRate 門檻告警。
- **crm_customers_jsonapi**：各 tier/region 的 lifetimeValue 加總或平均、openTickets 過多告警、active 佔比。
- **iot_readings_wrapped**：各 sensor 溫度趨勢、alarm 事件時間軸（timeline）、溫度超標告警。
- **finance_txns_graphql**：各 category 支出（bar/pareto）、status 分布、大額或 failed 交易告警。

## 建議測法

```
tmp_data/<某檔> ──(langgraph agent)──▶ 正規化 → 剖析 → 轉換 → 告警 → 圖表 → 報表
```
資料在 graph state 流動；圖檔/報告寫進該次 run 的暫存目錄（非共用），不落 skill 資料夾。
```
python test_skill_agent.py --provider openai --model gpt-4o --api-key sk-... \
    --data tmp_data/sales_events_nested.json --request "彙整各品類營收並畫圖、標出高額訂單、生成報表"
```
