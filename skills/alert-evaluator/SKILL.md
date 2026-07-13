---
name: alert-evaluator
description: 依告警規則（rule spec）評估專案標準的 Canonical Dataset，產出結構化告警清單（含 severity、命中的列/指標、訊息）。支援逐列門檻條件與整體指標門檻。當需要「對資料做告警/監控判斷」——例如標出超出門檻的列、未付款過多、總指標跌破底線時使用；通常接在 data-transform 之後（複雜衍生先算好，再判門檻）。
---

# Alert Evaluator

依一組**告警規則**評估 Canonical Dataset，輸出結構化告警。LLM 把告警需求翻成 rule spec，
判斷全在腳本裡確定性執行。**本 skill 只做「門檻判斷」**；複雜衍生（環比、離群、連續 N 期）
請先用 `data-transform` 算成欄位，再用本 skill 判該欄。

## 輸入與產出

- 輸入：符合契約的 Canonical Dataset（通常是 `data-transform` 的輸出）。
- 產出：一份告警報告 JSON：`summary`（總數、各 severity 計數）+ `alerts[]`（每則含 severity、命中位置、訊息）。

## 步驟

1. 想清楚要告警什麼、分幾級。規則型別與範例見 [`references/rule-types.md`](references/rule-types.md)，
   分級指引見 [`references/severity-guide.md`](references/severity-guide.md)。
2. 撰寫 rule spec（合法形狀見 [`references/alert-spec.schema.json`](references/alert-spec.schema.json)）。
   - `scope: "row"`：逐列判 `when` 運算式，命中就一則告警；`message` 可用 `{欄名}`。
   - `scope: "aggregate"`：對整體算 `metric`（或 `count_where`）與 `threshold` 比較。
3. 執行評估：
   ```bash
   python scripts/evaluate_alerts.py <canonical_dataset.json> --spec <rules.json> [--out out.json]
   ```
4. 把 `summary` 與 `alerts` 整理成給人看的重點：先講「有幾則、最嚴重到哪一級」，再逐則說明。

**最小可用範例**（`spec_version` 與 `kind` 必填）：

```json
{
  "spec_version": "1.0",
  "kind": "alert",
  "rules": [
    {"id": "high_amount", "severity": "warning", "scope": "row",
     "when": "amount > 2000", "message": "金額異常：{order_id} = {amount}"},
    {"id": "too_many_unpaid", "severity": "critical", "scope": "aggregate",
     "count_where": "paid == False", "op": ">", "threshold": 2,
     "message": "未付款訂單數 {value} 超過 {threshold}"}
  ]
}
```

## 注意事項

- `when` / `count_where` 的運算式語法與 `data-transform` 相同（含 dotted 欄名、白名單函式、缺值安全）。
- 規則若參照不存在的欄位或缺必要欄位，腳本會**報錯指出問題**，據此修正。
- 判斷邏輯（門檻多少、算什麼）由 LLM 依業務決定並反映在 spec；本 skill 不替你決定業務門檻。
