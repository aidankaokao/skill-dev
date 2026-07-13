#!/usr/bin/env python3
"""skill-scaffold 的最小 smoke test（可獨立執行，純標準函式庫）。

執行：
    python skills/skill-scaffold/tests/run_smoke.py
"""
import sys
import tempfile
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL / "scripts"))

import scaffold as sf  # noqa: E402
import lint_skill as ln  # noqa: E402


def check(condition, message):
    mark = "✓" if condition else "✗"
    print(f"  [{mark}] {message}")
    if not condition:
        raise SystemExit(f"smoke 失敗：{message}")


def main():
    tmp = Path(tempfile.mkdtemp())

    print("1) 產生骨架")
    desc = "示範用 skill：對 Canonical Dataset 做 X 處理，當使用者需要 Y 時使用。"
    skill_dir = sf.scaffold_skill("demo-skill", desc, tmp, uses_core=True)
    check(skill_dir == tmp / "demo-skill", "skill 目錄路徑正確")
    check((skill_dir / "SKILL.md").is_file(), "SKILL.md 已建立")
    check((skill_dir / "scripts" / "main.py").is_file(), "scripts/main.py 已建立")
    check((skill_dir / "tests" / "run_smoke.py").is_file(), "tests/run_smoke.py 已建立")
    check((skill_dir / "references").is_dir() and (skill_dir / "assets").is_dir(),
          "references/ 與 assets/ 已建立")

    print("2) frontmatter 與 --uses-core")
    meta, _ = ln.parse_frontmatter((skill_dir / "SKILL.md").read_text(encoding="utf-8"))
    check(meta.get("name") == "demo-skill", "frontmatter name 正確")
    check("示範用 skill" in meta.get("description", ""), "frontmatter description 帶入")
    check("import skill_core" in (skill_dir / "scripts" / "main.py").read_text(encoding="utf-8"),
          "--uses-core 的腳本含 skill_core 引入")

    print("3) lint 通過剛生成的骨架")
    issues = ln.lint(skill_dir)
    errors = [i for i in issues if i["level"] == "error"]
    check(errors == [], f"骨架 lint 無 error：{errors}")

    print("4) lint 抓出缺 description 的 skill")
    bad = tmp / "bad-skill"
    bad.mkdir()
    (bad / "SKILL.md").write_text(
        "---\nname: bad-skill\n---\n\n# Bad\n\n這是一段夠長的內文，用來避免內文過短的警告訊息干擾測試。\n",
        encoding="utf-8")
    bad_issues = ln.lint(bad)
    check(any(i["level"] == "error" and "description" in i["message"] for i in bad_issues),
          "缺 description 被判為 error")

    print("5) 非法名稱被拒")
    try:
        sf.scaffold_skill("Bad Name", "x 描述", tmp)
        check(False, "非法名稱應報錯")
    except ValueError:
        check(True, "非法名稱如預期報錯")

    print("\n全部通過 ✓")


if __name__ == "__main__":
    main()
