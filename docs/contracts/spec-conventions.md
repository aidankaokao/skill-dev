# Spec 慣例

> skill-dev 的核心架構原則：**LLM 產生 spec、腳本執行 spec**。本文件凍結「spec 長什麼樣、怎麼驗證」的共同慣例。凍結於 Phase 0。

## 什麼是 spec

Spec 是一份**結構化 JSON**，描述「這一步要做什麼」，由 agent（LLM）依業務需求填出，交給該 skill 的腳本**確定性執行**。
例如 `data-transform` 的 transform spec、`chart-builder` 的 chart spec、`alert-evaluator` 的 rule spec。

LLM 的工作止於「填對 spec」；所有算數、聚合、畫圖、排版都在腳本裡發生。

## 共同結構

每份 spec 至少包含：

```jsonc
{
  "spec_version": "1.0",     // 該類 spec 的版本，供相容性判斷
  "kind": "transform",       // spec 種類：mapping / transform / rule / chart / report
  // ...以下為各 kind 專屬欄位
}
```

- `spec_version`：字串，semver 前綴即可（如 `"1.0"`）。腳本可據此決定如何解讀。
- `kind`：字串，標明是哪一類 spec，對應到負責執行的 skill。

## 每個 skill 自帶 schema

- 每個 skill 在自己的資料夾提供一份 **JSON Schema**（建議放 `references/<kind>-spec-schema.json`，並用同名 `.md` 說明）。
- 該 schema 是「這類 spec 的合法形狀」的事實來源。
- Schema 檔隨 skill 一起走（未來上架 registry 時也隨包分發）。

## 執行前一律驗證（原則 6）

腳本在執行 spec 前，**先用 `skill_core.validate` 驗證**，壞 spec 立即失敗、可重試——而不是默默算出錯誤結果。

```python
import skill_core as sc

schema = sc.load_schema("references/transform-spec-schema.json")
sc.validate(spec, schema, label="transform spec")   # 不合法會拋 SpecValidationError
# ...通過後才真正執行 spec
```

失敗時 `SpecValidationError` 會列出每個錯誤的位置與原因，方便回饋給 LLM 重填。

## 撰寫 SKILL.md 時的分工

- **`SKILL.md` 正文**：教 LLM「何時用這個 skill、spec 的欄位大意、常見範式」，保持精簡。
- **`references/<kind>-spec-schema.json`**：spec 的完整合法形狀（機器驗證）。
- **`references/*.md`**：各欄位/各 op 的細節、業務範式（recipes），LLM 需要時才拉（漸進式揭露）。

## 業務邏輯放哪裡（原則 3）

不同客戶/不同 API 的差異，應表現為**不同的 spec 內容**或 skill 資料夾內的**設定/規則檔**，
而不是散落在 prompt 或硬編碼在某個大函式裡。換場景 = 換一份 spec，不是改程式。
