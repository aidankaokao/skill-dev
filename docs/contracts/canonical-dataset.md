# Canonical Dataset 契約

> 這是 skill-dev 所有 skill 之間流動的**標準資料格式**。凍結於 Phase 0。
> 事實來源（機器驗證）：[`core/skill_core/schemas/canonical_dataset.schema.json`](../../core/skill_core/schemas/canonical_dataset.schema.json)。
> 參考實作：[`core/skill_core/dataset.py`](../../core/skill_core/dataset.py)。

## 為什麼需要它

各 skill（正規化、轉換、告警、畫圖、報告）之所以能串接組合，是因為它們**讀寫同一種資料格式**。
沒有這份契約，每個 skill 的輸入輸出各說各話，就無法拼成流水線。

## 格式

```jsonc
{
  "records": [                       // 列式記錄，每筆是「欄位 -> 值」
    {"order_id": "0007", "amount": "1,299.00", "created_date": "2026-01-05"}
  ],
  "schema": [                        // 欄位描述，與 records 的欄位對應
    {"name": "order_id",     "dtype": "number",   "semantic": "id",       "nullable": false},
    {"name": "amount",       "dtype": "number",   "semantic": "currency", "nullable": true},
    {"name": "created_date", "dtype": "datetime", "semantic": "date",     "nullable": false}
  ],
  "meta": {                          // 資料集層級中繼資料
    "source": "api:orders",
    "rows": 1,
    "generated_at": "2026-07-11T00:00:00"
  }
}
```

### `records`
- 陣列，每個元素是一筆記錄（物件）。
- 值可為字串、數字、布林、null。日期以字串表示（ISO 為佳）。

### `schema`（每欄一項）
| 欄位 | 必填 | 說明 |
|------|------|------|
| `name` | ✓ | 欄位名稱 |
| `dtype` | ✓ | 基礎型別，四選一：`number` / `text` / `datetime` / `bool` |
| `semantic` | | 語意型別（開放字彙），見下 |
| `nullable` | | 該欄是否出現過缺值或缺鍵 |

### `meta`
| 欄位 | 必填 | 說明 |
|------|------|------|
| `rows` | ✓ | 記錄筆數 |
| `source` | | 資料來源（例：`api:orders`、`db:sales`） |
| `generated_at` | | 產生時間戳；建議由 pipeline 外部帶入固定值 |

## `dtype` 與 `semantic` 的分工

- **`dtype`** 是「值長什麼樣」：只有 4 種，供程式決定怎麼解析/計算。
- **`semantic`** 是「這欄代表什麼業務意義」：開放字彙，供下游決定怎麼**用**（畫什麼圖、要不要當金額格式化）。

建議的 `semantic` 字彙（可自行擴充）：
`date` / `datetime` / `currency` / `percentage` / `id` / `category` / `email` / `url` / `phone` / `boolean` / `quantity` / `text`

**關鍵規則**：帶前導零的 `id`、電話、郵遞區號常被 `dtype` 判成 `number`，但 `semantic` 必須標成 `id` / `phone` 等，保住「不要當數字運算」的意圖。名稱提示（`infer_semantic`）就是為此。

## 用法（skill 腳本共用 `skill_core`）

```python
import skill_core as sc

# 由 raw records 組出 Canonical Dataset（自動推斷 schema）
ds = sc.make_dataset(records, source="api:orders", generated_at=ts)

# 讀寫中間產物
sc.save(ds, "step1.json")
ds = sc.load("step1.json")

# 驗證是否符合契約（不符合會拋 SpecValidationError）
sc.validate_dataset(ds)
```

## 相容性

- 契約以 `schema.name + dtype` 為穩定核心。新增 `semantic` 值屬相容變更。
- 若未來要改動必填欄位或 `dtype` 列舉，屬破壞性變更，需升版並更新本文件與 JSON Schema。
