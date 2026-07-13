# 自動生成報表

## 資料摘要

需求：算各 category 的總支出、由大到小排序，畫成柏拉圖(pareto)，並標出金額超過 5000 或 status 為 failed 
  的交易，最後生成報表

**轉換後資料**

| node.category | total_expenditure |
| --- | --- |
| Hardware | 11500 |
| Software | 8750 |

![圖表](/home/aidankao/aidan/projects/skill-dev/reports/run_kvj11ycn/chart.png)
*圖表*

**告警**

- **[WARNING]** 警告：在類別中有 2 筆交易金額超過 5000。
- **[WARNING]** 警告：在類別中有 1 筆交易狀態為 failed。
