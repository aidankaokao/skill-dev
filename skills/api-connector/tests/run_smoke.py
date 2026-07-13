#!/usr/bin/env python3
"""api-connector 的最小 smoke test（離線：以假 sender 測分頁/重試邏輯，不連網）。

執行：
    python skills/api-connector/tests/run_smoke.py
"""
import os
import sys
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
REPO = SKILL.parents[1]
sys.path.insert(0, str(SKILL / "scripts"))
sys.path.insert(0, str(REPO / "core"))

import fetch_api as fa  # noqa: E402

NOSLEEP = lambda _s: None  # noqa: E731


def check(condition, message):
    mark = "✓" if condition else "✗"
    print(f"  [{mark}] {message}")
    if not condition:
        raise SystemExit(f"smoke 失敗：{message}")


def main():
    print("1) build_url / get_by_path")
    check(fa.build_url("http://x/y", {"a": 1, "b": "c"}) == "http://x/y?a=1&b=c", "build_url 加 query")
    check(fa.get_by_path({"data": {"items": [1, 2]}}, "data.items") == [1, 2], "get_by_path dot 路徑")

    print("2) build_headers（bearer，用環境變數）")
    os.environ["SMOKE_TOK"] = "abc123"
    try:
        h = fa.build_headers({"auth": {"type": "bearer", "token_env": "SMOKE_TOK"}})
        check(h["Authorization"] == "Bearer abc123", "bearer header 正確")
    finally:
        del os.environ["SMOKE_TOK"]

    print("3) page 分頁：串接多頁直到空頁")
    pages = [
        {"data": {"items": [{"id": 1}, {"id": 2}]}},
        {"data": {"items": [{"id": 3}]}},
        {"data": {"items": []}},
    ]
    calls = {"n": 0}

    def sender_pages(req):
        i = calls["n"]
        calls["n"] += 1
        data = pages[i] if i < len(pages) else {"data": {"items": []}}
        return {"status": 200, "json": data, "text": ""}

    spec = {"url": "http://x", "record_path": "data.items", "pagination": {"type": "page"}}
    result = fa.fetch(spec, sender=sender_pages, sleep=NOSLEEP)
    check(result["record_count"] == 3 and result["pages_fetched"] == 2,
          f"串接 3 筆 / 2 頁：{result['record_count']}, {result['pages_fetched']}")

    print("4) 無 record_path：pass-through 原始回應")
    single = fa.fetch({"url": "http://x", "pagination": {"type": "none"}},
                      sender=lambda req: {"status": 200, "json": {"hello": "world"}, "text": ""},
                      sleep=NOSLEEP)
    check(single == {"hello": "world"}, "單次請求回傳原文")

    print("5) retry：500 兩次後成功")
    seq = [
        {"status": 500, "json": None, "text": "err"},
        {"status": 500, "json": None, "text": "err"},
        {"status": 200, "json": {"ok": True}, "text": ""},
    ]
    rc = {"n": 0}

    def sender_retry(req):
        r = seq[rc["n"]]
        rc["n"] += 1
        return r

    out = fa.fetch({"url": "http://x", "pagination": {"type": "none"}, "retry": {"max": 3, "backoff": 0}},
                   sender=sender_retry, sleep=NOSLEEP)
    check(out == {"ok": True} and rc["n"] == 3, f"重試 3 次後成功：calls={rc['n']}")

    print("\n全部通過 ✓")


if __name__ == "__main__":
    main()
