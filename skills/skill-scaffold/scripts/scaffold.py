#!/usr/bin/env python3
"""產生一個符合本專案慣例的新 skill 骨架。

用法:
    python scaffold.py <skill-name> --description "第三人稱：做什麼 + 何時用" \
        [--dest skills] [--uses-core] [--no-script]

會建立 <dest>/<skill-name>/ ，內含 SKILL.md、scripts/、references/、assets/、tests/。
只依賴標準函式庫。
"""
import argparse
import re
import sys
from pathlib import Path

_NAME_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")

_SKILL_MD = """---
name: __NAME__
description: __DESC__
---

# __TITLE__

<一句話說明這個 skill 做什麼；若是「LLM 填 spec、腳本執行」型，在此點明>。

## 使用時機

- <什麼情況下該用這個 skill；描述要與 frontmatter 的 description 呼應>

## 輸入與產出

- 輸入：<例如：符合契約的 Canonical Dataset，或某種 spec>
- 產出：<例如：另一個 Canonical Dataset、一個檔案、一份報告>

## 步驟

1. <步驟一>
2. 執行：
   ```bash
   python scripts/main.py <args>
   ```

## 注意事項

- <邊界情況、常見錯誤、與其他 skill 的搭配>
"""

_SCRIPT_CORE = '''#!/usr/bin/env python3
"""<TODO：這個腳本做什麼>。"""
import argparse
import json
import sys
from pathlib import Path

# 讓 skill_core 可被 import：已安裝則直接用；否則於 repo 內往上尋找 core/
try:
    import skill_core as sc
except ImportError:
    for _parent in Path(__file__).resolve().parents:
        _core = _parent / "core"
        if (_core / "skill_core" / "__init__.py").exists():
            sys.path.insert(0, str(_core))
            break
    import skill_core as sc


def main():
    ap = argparse.ArgumentParser(description="TODO")
    ap.add_argument("dataset", help="輸入 Canonical Dataset JSON")
    ap.add_argument("--out", help="輸出檔（省略則印到 stdout）")
    args = ap.parse_args()

    dataset = json.loads(Path(args.dataset).read_text(encoding="utf-8"))
    sc.validate_dataset(dataset)  # 若消費 Canonical Dataset，先驗證
    # TODO: 實作核心邏輯（確定性計算放這裡，別讓 LLM 心算）
    result = dataset

    output = json.dumps(result, ensure_ascii=False, indent=2)
    if args.out:
        Path(args.out).write_text(output, encoding="utf-8")
        print(f"已寫出 {args.out}")
    else:
        print(output)


if __name__ == "__main__":
    main()
'''

_SCRIPT_PLAIN = '''#!/usr/bin/env python3
"""<TODO：這個腳本做什麼>。只依賴標準函式庫。"""
import argparse
import sys


def main():
    ap = argparse.ArgumentParser(description="TODO")
    ap.add_argument("input", help="TODO")
    args = ap.parse_args()
    # TODO: 實作核心邏輯
    print(args.input)


if __name__ == "__main__":
    main()
'''

_SMOKE = '''#!/usr/bin/env python3
"""__NAME__ 的最小 smoke test（可獨立執行）。TODO 填入實際檢查。"""
import sys
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL / "scripts"))


def check(condition, message):
    mark = "\\u2713" if condition else "\\u2717"
    print(f"  [{mark}] {message}")
    if not condition:
        raise SystemExit(f"smoke \\u5931\\u6557\\uff1a{message}")


def main():
    check(True, "TODO: 換成實際檢查")
    print("\\n\\u5168\\u90e8\\u901a\\u904e \\u2713")


if __name__ == "__main__":
    main()
'''


def scaffold_skill(name, description, dest_dir, uses_core=False, with_script=True):
    if not _NAME_RE.match(name):
        raise ValueError(f"skill 名稱不合法：{name}（需小寫字母/數字，用連字號分隔）")
    if not description or not description.strip():
        raise ValueError("必須提供非空的 description")

    skill_dir = Path(dest_dir) / name
    if skill_dir.exists():
        raise ValueError(f"目標已存在：{skill_dir}")

    for sub in ("scripts", "references", "assets", "tests"):
        (skill_dir / sub).mkdir(parents=True)
    (skill_dir / "references" / ".gitkeep").write_text("", encoding="utf-8")
    (skill_dir / "assets" / ".gitkeep").write_text("", encoding="utf-8")

    title = name.replace("-", " ").title()
    skill_md = _SKILL_MD.replace("__NAME__", name).replace("__DESC__", description.strip()).replace("__TITLE__", title)
    (skill_dir / "SKILL.md").write_text(skill_md, encoding="utf-8")

    if with_script:
        (skill_dir / "scripts" / "main.py").write_text(
            _SCRIPT_CORE if uses_core else _SCRIPT_PLAIN, encoding="utf-8")

    (skill_dir / "tests" / "run_smoke.py").write_text(
        _SMOKE.replace("__NAME__", name), encoding="utf-8")

    return skill_dir


def main():
    ap = argparse.ArgumentParser(description="產生一個新 skill 骨架")
    ap.add_argument("name", help="skill 名稱（小寫、連字號，例：sales-forecast）")
    ap.add_argument("--description", required=True, help="frontmatter 的 description（第三人稱：做什麼+何時用）")
    ap.add_argument("--dest", default="skills", help="放置目錄（預設 skills）")
    ap.add_argument("--uses-core", action="store_true", help="腳本骨架含 skill_core 引入（資料家族 skill）")
    ap.add_argument("--no-script", action="store_true", help="不產生 scripts/main.py（純文件型 skill）")
    args = ap.parse_args()

    try:
        skill_dir = scaffold_skill(args.name, args.description, args.dest,
                                   uses_core=args.uses_core, with_script=not args.no_script)
    except ValueError as exc:
        print(f"[錯誤] {exc}", file=sys.stderr)
        sys.exit(1)

    print(f"已建立 skill 骨架：{skill_dir}")
    print("下一步：編輯 SKILL.md（尤其把 description 寫好）、填 scripts/ 與 references/、")
    print(f"       完成後用 lint 檢查：python {Path(__file__).parent / 'lint_skill.py'} {skill_dir}")


if __name__ == "__main__":
    main()
