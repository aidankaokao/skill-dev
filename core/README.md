# skill_core

skill-dev 的**共用核心**：標準資料契約（Canonical Dataset）與 spec 驗證。所有 skill 的腳本都以此為基礎，確保各階段能組合、且 LLM 產出的 spec 執行前先被驗證。

- 契約說明：[`../docs/contracts/canonical-dataset.md`](../docs/contracts/canonical-dataset.md)
- spec 慣例：[`../docs/contracts/spec-conventions.md`](../docs/contracts/spec-conventions.md)
- JSON Schema（事實來源）：[`skill_core/schemas/canonical_dataset.schema.json`](skill_core/schemas/canonical_dataset.schema.json)

## 安裝

```bash
pip install -e core          # 於專案根目錄執行；會一併裝上 jsonschema
```

或不安裝、直接把 `core/` 加入 `PYTHONPATH` / `sys.path`（smoke test 已內建此處理）。

## API 速覽

```python
import skill_core as sc

ds = sc.make_dataset(records, source="api:orders", generated_at=ts)  # 組出 Canonical Dataset
sc.save(ds, "step.json"); ds = sc.load("step.json")                  # 讀寫
sc.validate_dataset(ds)                                              # 契約驗證

schema = sc.load_schema("references/xxx-spec-schema.json")
sc.validate(spec, schema, label="xxx spec")                         # spec 驗證（原則 6）

sc.infer_dtype(values)          # -> number/text/datetime/bool
sc.infer_semantic(name, dtype)  # -> id/currency/date/...
```

## 驗證（由你手動執行）

```bash
python core/tests/run_smoke.py
```

預期輸出每項標 `✓`、最後印「全部通過 ✓」。若未安裝 jsonschema，型別/語意推斷段落仍會跑並通過，契約/spec 驗證段落會被略過並提示安裝。
