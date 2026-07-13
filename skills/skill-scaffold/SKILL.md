---
name: skill-scaffold
description: 產生符合本專案慣例的新 skill 骨架，並檢查（lint）現有 skill 是否合規（frontmatter、description、被引用檔案是否存在）。當要新增一個 skill、或想驗證某個 skill 的結構與 SKILL.md 是否寫對時使用。這是開發者/作者在「建立 skill」時用的工具，不是資料處理流程的一環。
---

# Skill Scaffold

用一個指令生出符合本專案慣例的新 skill 骨架，並提供 lint 檢查。這是「用 skill 來建 skill」的
meta-skill——也是未來團隊 skill registry 的前置（統一包結構 + 驗證閘門）。

本 skill 只做**檔案骨架生成與結構檢查**，與資料處理無關，因此**不依賴 `skill_core`**（純標準函式庫）。

## 使用時機

- 要新增一個 skill，想要一致的資料夾結構與 SKILL.md 範本。
- 想檢查某個 skill 是否合規（name/description、被引用的檔案是否存在）。

## 步驟

### 產生新 skill 骨架
```bash
python scripts/scaffold.py <skill-name> --description "第三人稱：做什麼 + 何時用" [--uses-core] [--no-script]
```
- `--uses-core`：腳本骨架會含 `skill_core` 引入（給會處理 Canonical Dataset 的資料家族 skill）。
- `--no-script`：純文件/工具型 skill，不產生 `scripts/main.py`。

會建立 `skills/<skill-name>/`，含 `SKILL.md`、`scripts/`、`references/`、`assets/`、`tests/run_smoke.py`。

### 檢查現有 skill
```bash
python scripts/lint_skill.py <skill-dir>
```
回報 error / warning；有 error 時 exit 1。

## 撰寫指引

新 skill 怎麼寫（尤其 **description 撰寫檢查清單**、架構原則、何時需要 core）見
[`references/authoring-guide.md`](references/authoring-guide.md)。

## 注意事項

- `skill-name` 需小寫字母/數字、用連字號分隔（如 `sales-forecast`）。
- scaffold 產生的是**骨架**：SKILL.md、scripts、smoke 都是 TODO 範本，需照 authoring-guide 填實。
- lint 目前檢查結構與 SKILL.md 引用；未來 registry 上線時會擴充成 manifest 驗證。
