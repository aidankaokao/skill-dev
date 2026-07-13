# Profile 輸出結構

`profile.py` 輸出一段 JSON。結構如下：

```jsonc
{
  "meta": { "source": "api:orders", "rows": 8, "generated_at": "..." },  // 沿用輸入 dataset 的 meta

  "shape": { "rows": 8, "columns": 6 },

  "completeness": {
    "total_cells": 48,          // rows × columns
    "missing_cells": 1,
    "missing_pct": 2.08
  },

  "duplicate_rows": 0,          // 完全重複的列數

  "columns": [                  // 每欄一項；共同欄位 + 型別專屬統計
    {
      "name": "amount",
      "dtype": "number",
      "semantic": "currency",
      "nullable": true,
      "count": 7,               // 非缺漏筆數
      "missing": 1,
      "missing_pct": 12.5,
      "distinct": 7,
      // number 專屬：
      "min": 500.0, "max": 2200.0,
      "mean": 1178.5714, "median": 1100.0, "std": 512.34,
      "zeros": 0, "negatives": 0,
      "outliers_3sigma": 0      // 超出 mean±3σ 的個數（std>0 時才有）
    }
    // 其他型別的專屬欄位：
    // datetime -> min / max / span_days
    // bool     -> true / false
    // text     -> top_values:[{value,count,pct}] / max_length
  ],

  "warnings": [                 // 資料品質警訊
    { "level": "info", "column": "order_id", "type": "unique_key",
      "message": "每列皆唯一，疑似識別碼/主鍵，..." }
  ]
}
```

## 型別專屬統計一覽

| dtype | 額外欄位 |
|---|---|
| `number` | `min` `max` `mean` `median` `std` `zeros` `negatives` `outliers_3sigma` |
| `datetime` | `min` `max` `span_days` |
| `bool` | `true` `false` |
| `text` | `top_values`（value/count/pct）`max_length` |

## warnings 的 type

`high_missing`（缺漏≥50%）、`constant`（單一值）、`unique_key`（每列唯一）、
`id_as_number`（語意 id 但型別 number）、`high_cardinality`（高基數文字欄）、
`outliers`（有超出 3σ 的值）。

`level` 為 `warn`（需處理）或 `info`（提醒）。
