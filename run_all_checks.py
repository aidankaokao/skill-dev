#!/usr/bin/env python3
"""一鍵總驗收：跑所有 smoke test + 對每個 skill 跑 lint，彙整成一張總表。

用法:
    python run_all_checks.py

涵蓋：
  - core/tests/run_smoke.py 與各 skills/*/tests/run_smoke.py
  - 用 skill-scaffold 的 lint_skill.py 檢查每個 skill
提示：安裝 jsonschema 與 matplotlib 可讓 smoke 覆蓋更完整（否則相關段落會自動略過）。
"""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PY = sys.executable
LINT = ROOT / "skills" / "skill-scaffold" / "scripts" / "lint_skill.py"


def run(cmd):
    proc = subprocess.run([PY, *cmd], cwd=str(ROOT), capture_output=True, text=True)
    return proc.returncode, (proc.stdout + proc.stderr).strip()


def _last_line(text):
    lines = [ln for ln in text.splitlines() if ln.strip()]
    return lines[-1] if lines else ""


def main():
    results = []  # (name, kind, ok, detail, full)

    # 1) smoke tests
    smokes = []
    core_smoke = ROOT / "core" / "tests" / "run_smoke.py"
    if core_smoke.is_file():
        smokes.append(("core", core_smoke))
    for smk in sorted(ROOT.glob("skills/*/tests/run_smoke.py")):
        smokes.append((smk.parents[1].name, smk))

    for name, path in smokes:
        code, out = run([str(path)])
        results.append((name, "smoke", code == 0, _last_line(out), out))

    # 2) lint each skill
    for skill_md in sorted(ROOT.glob("skills/*/SKILL.md")):
        name = skill_md.parent.name
        code, out = run([str(LINT), str(skill_md.parent)])
        results.append((name, "lint", code == 0, _last_line(out), out))

    # 3) 總表
    name_w = max((len(n) for n, *_ in results), default=4)
    print(f"\n{'SKILL'.ljust(name_w)}  {'CHECK':<6} {'STATUS':<6} DETAIL")
    print("-" * (name_w + 40))
    for name, kind, ok, detail, _full in results:
        status = "PASS" if ok else "FAIL"
        print(f"{name.ljust(name_w)}  {kind:<6} {status:<6} {detail[:60]}")

    failures = [r for r in results if not r[2]]
    if failures:
        print("\n=== 失敗詳情 ===")
        for name, kind, _ok, _detail, full in failures:
            print(f"\n--- {name} / {kind} ---\n{full}")

    passed = sum(1 for r in results if r[2])
    print(f"\n總計：{passed}/{len(results)} 通過"
          + (f"，{len(failures)} 失敗" if failures else "，全部通過 ✓"))
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
