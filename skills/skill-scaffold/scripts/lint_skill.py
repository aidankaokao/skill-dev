#!/usr/bin/env python3
"""檢查一個 skill 資料夾是否符合本專案慣例。

用法:
    python lint_skill.py <skill-dir>

檢查：SKILL.md 存在、frontmatter 有 name（且與資料夾同名）與 description（非空、<=1024）、
內文非空、SKILL.md 中引用的本地檔案（references/ scripts/ assets/）確實存在。
有任何 error 時 exit 1。只依賴標準函式庫。
"""
import re
import sys
from pathlib import Path

_NAME_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
_LINK_RE = re.compile(r"\]\(([^)]+)\)")
_LOCAL_PREFIX = ("scripts/", "references/", "assets/")


def parse_frontmatter(text):
    m = re.match(r"^---\s*\n(.*?)\n---\s*\n?(.*)$", text, re.DOTALL)
    if not m:
        return None, text
    front, body = m.group(1), m.group(2)
    meta = {}
    for line in front.splitlines():
        if ":" in line:
            key, _, value = line.partition(":")
            meta[key.strip()] = value.strip()
    return meta, body


def _referenced_paths(text):
    """只檢查 markdown 連結 ](路徑) 指向的本地檔案；行內反引號多為示意，不檢查以免誤報。"""
    candidates = set()
    for raw in _LINK_RE.findall(text):
        target = raw.split("#", 1)[0].strip()
        if target.startswith(_LOCAL_PREFIX):
            candidates.add(target)
    return sorted(candidates)


def lint(skill_dir):
    skill_dir = Path(skill_dir)
    issues = []

    def err(msg):
        issues.append({"level": "error", "message": msg})

    def warn(msg):
        issues.append({"level": "warning", "message": msg})

    skill_md = skill_dir / "SKILL.md"
    if not skill_md.is_file():
        err("缺少 SKILL.md")
        return issues

    text = skill_md.read_text(encoding="utf-8")
    meta, body = parse_frontmatter(text)
    if meta is None:
        err("SKILL.md 缺少 YAML frontmatter（--- 區塊）")
        return issues

    name = meta.get("name")
    if not name:
        err("frontmatter 缺少 name")
    else:
        if not _NAME_RE.match(name):
            err(f"name 格式不合法：{name}（需小寫字母/數字，用連字號）")
        if name != skill_dir.name:
            warn(f"name（{name}）與資料夾名（{skill_dir.name}）不一致")

    description = meta.get("description")
    if not description:
        err("frontmatter 缺少 description（Claude 用它判斷是否載入此 skill）")
    else:
        if len(description) > 1024:
            err(f"description 過長（{len(description)} 字，上限 1024）")
        if len(description) < 20:
            warn("description 過短，建議寫清楚「做什麼 + 何時用」")

    if len(body.strip()) < 50:
        warn("SKILL.md 內文過短，建議補上使用時機/步驟/注意事項")

    for target in _referenced_paths(text):
        if not (skill_dir / target).exists():
            err(f"SKILL.md 引用了不存在的檔案：{target}")

    return issues


def main():
    if len(sys.argv) != 2:
        print("用法：python lint_skill.py <skill-dir>", file=sys.stderr)
        sys.exit(2)

    skill_dir = Path(sys.argv[1])
    issues = lint(skill_dir)
    errors = [i for i in issues if i["level"] == "error"]

    if not issues:
        print(f"✓ {skill_dir.name}：通過（無問題）")
        sys.exit(0)

    for i in issues:
        mark = "✗" if i["level"] == "error" else "⚠"
        print(f"  [{mark}] {i['level']}: {i['message']}")

    print(f"\n{len(errors)} 個 error、{len(issues) - len(errors)} 個 warning")
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()
