# 自動生成報表

## 資料摘要

需求：算各 category 的總支出、由大到小排序，畫成柏拉圖(pareto)，並標出金額超過 5000 或 status 為 failed 
  的交易，最後生成報表

**轉換後資料**

| node.category | total_spending |
| --- | --- |
| Hardware | 11500 |
| Software | 8750 |
| Marketing | 980 |
| Travel | 470.5 |

![圖表](/home/aidankao/aidan/projects/skill-dev/reports/run_wfncr0og/chart.png)
*圖表*

**告警**

- **[WARNING]** 交易 TX0005 的金額超過 5000 或狀態為 failed
- **[WARNING]** 交易 TX0006 的金額超過 5000 或狀態為 failed
- **[WARNING]** 交易 TX0008 的金額超過 5000 或狀態為 failed
