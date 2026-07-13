# 自動生成報表

## 資料摘要

需求：算各 category 的總支出、由大到小排序，畫成柏拉圖(pareto)，並標出金額超過 5000 或 status 為 failed 
  的交易，最後生成報表

**轉換後資料**

| node.category | amount_total | amount_total_cumsum | is_highlighted |
| --- | --- | --- | --- |
| Hardware | 11500 | 11500 | True |
| Software | 8750 | 20250 | True |
| Marketing | 980 | 21230 | False |
| Travel | 470.5 | 21700.5 | False |

![圖表](/home/aidankao/aidan/projects/skill-dev/reports/run_7_03tdqs/chart.png)
*圖表*

**告警**

- **[WARNING]** 交易金額 6700.0 超過 5000，分類：Hardware，狀態：cleared
- **[WARNING]** 交易金額 5400.0 超過 5000，分類：Software，狀態：pending
- **[WARNING]** 交易狀態為 failed，金額：150.0，分類：Travel
