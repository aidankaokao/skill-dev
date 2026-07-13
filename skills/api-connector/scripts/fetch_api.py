#!/usr/bin/env python3
"""依 request spec 呼叫外部 API（含 auth、分頁、retry/backoff、rate-limit），輸出原始資料。

用法:
    python fetch_api.py --spec <request.json> [--out out.json]

輸出交給 api-response-normalizer 正規化：
- 有 record_path（或有分頁）→ 輸出 {"records":[...跨頁串接...], "source", "pages_fetched", "record_count"}。
- 無 record_path（單次請求）→ 直接輸出該次回應（pass-through）。

「送出 HTTP」與「分頁/重試邏輯」分離：fetch() 可注入 sender/sleep 以離線測試。
"""
import argparse
import base64
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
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

HERE = Path(__file__).resolve().parent
SPEC_SCHEMA = HERE.parent / "references" / "request-spec.schema.json"

_DEFAULT_RETRY_STATUS = [429, 500, 502, 503, 504]


# --------------------------------------------------------------------------- #
# 請求建構
# --------------------------------------------------------------------------- #
def _env(name):
    val = os.environ.get(name)
    if val is None:
        raise ValueError(f"缺少環境變數：{name}（auth 需要）")
    return val


def build_headers(spec):
    headers = dict(spec.get("headers", {}))
    auth = spec.get("auth")
    if not auth:
        return headers
    atype = auth.get("type")
    if atype == "bearer":
        token = _env(auth["token_env"]) if "token_env" in auth else auth.get("token", "")
        headers["Authorization"] = f"Bearer {token}"
    elif atype == "basic":
        user = _env(auth["user_env"]) if "user_env" in auth else auth.get("user", "")
        pw = _env(auth["pass_env"]) if "pass_env" in auth else auth.get("password", "")
        token = base64.b64encode(f"{user}:{pw}".encode()).decode()
        headers["Authorization"] = f"Basic {token}"
    elif atype == "header":
        value = _env(auth["value_env"]) if "value_env" in auth else auth.get("value", "")
        headers[auth["name"]] = value
    else:
        raise ValueError(f"未知的 auth type：{atype}")
    return headers


def build_url(url, params):
    if not params:
        return url
    query = urllib.parse.urlencode(params)
    sep = "&" if urllib.parse.urlparse(url).query else "?"
    return f"{url}{sep}{query}"


def get_by_path(data, path):
    if not path or path in ("$", "."):
        return data
    cur = data
    for part in path.split("."):
        if not isinstance(cur, dict) or part not in cur:
            return None
        cur = cur[part]
    return cur


# --------------------------------------------------------------------------- #
# 送出（可注入）
# --------------------------------------------------------------------------- #
def default_sender(req):
    data = None
    headers = dict(req.get("headers", {}))
    if req.get("body") is not None:
        data = json.dumps(req["body"]).encode("utf-8")
        headers.setdefault("Content-Type", "application/json")
    request = urllib.request.Request(req["url"], data=data, method=req.get("method", "GET"),
                                     headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=req.get("timeout", 30)) as resp:
            status, text = resp.status, resp.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        status, text = exc.code, exc.read().decode("utf-8", "replace")
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        parsed = None
    return {"status": status, "json": parsed, "text": text}


def _send_with_retry(sender, req, retry, sleep):
    max_attempts = (retry or {}).get("max", 1)
    backoff = (retry or {}).get("backoff", 0.5)
    on_status = set((retry or {}).get("on_status", _DEFAULT_RETRY_STATUS))
    attempt = 0
    while True:
        attempt += 1
        try:
            resp = sender(req)
        except Exception:
            if attempt >= max_attempts:
                raise
            sleep(backoff * (2 ** (attempt - 1)))
            continue
        if resp.get("status") in on_status and attempt < max_attempts:
            sleep(backoff * (2 ** (attempt - 1)))
            continue
        return resp


# --------------------------------------------------------------------------- #
# 分頁 + 主流程
# --------------------------------------------------------------------------- #
def fetch(spec, sender=None, sleep=None):
    sender = sender or default_sender
    sleep = sleep or time.sleep

    method = spec.get("method", "GET")
    url = spec["url"]
    headers = build_headers(spec)
    base_params = dict(spec.get("params", {}))
    body = spec.get("body")
    timeout = spec.get("timeout", 30)
    retry = spec.get("retry")
    rate = (spec.get("rate_limit") or {}).get("min_interval")
    record_path = spec.get("record_path")
    max_pages = spec.get("max_pages", 20)
    pag = spec.get("pagination") or {"type": "none"}
    ptype = pag.get("type", "none")

    last_time = [None]

    def send(params):
        if rate and last_time[0] is not None:
            wait = rate - (time.monotonic() - last_time[0])
            if wait > 0:
                sleep(wait)
        req = {"method": method, "url": build_url(url, params), "headers": headers,
               "body": body, "timeout": timeout}
        resp = _send_with_retry(sender, req, retry, sleep)
        last_time[0] = time.monotonic()
        if resp.get("status", 0) >= 400:
            raise ValueError(f"API 回應錯誤 status={resp['status']}：{(resp.get('text') or '')[:200]}")
        return resp

    # 單次、無 record_path：直接回傳原始回應
    if ptype == "none" and not record_path:
        return send(dict(base_params))["json"]

    records = []
    pages = 0

    if ptype == "none":
        resp = send(dict(base_params))
        recs = get_by_path(resp["json"], record_path) or []
        records.extend(recs)
        pages = 1
    elif ptype == "page":
        page_param = pag.get("page_param", "page")
        page = pag.get("start", 1)
        while pages < max_pages:
            params = dict(base_params)
            params[page_param] = page
            if pag.get("size_param") and pag.get("size"):
                params[pag["size_param"]] = pag["size"]
            resp = send(params)
            recs = get_by_path(resp["json"], record_path) or []
            if not recs:
                break
            records.extend(recs)
            pages += 1
            page += 1
    elif ptype == "offset":
        offset_param = pag.get("offset_param", "offset")
        size_param = pag.get("size_param", "limit")
        size = pag.get("size", 100)
        offset = pag.get("start", 0)
        while pages < max_pages:
            params = dict(base_params)
            params[offset_param] = offset
            params[size_param] = size
            resp = send(params)
            recs = get_by_path(resp["json"], record_path) or []
            if not recs:
                break
            records.extend(recs)
            pages += 1
            offset += size
    elif ptype == "cursor":
        cursor_path = pag["cursor_path"]
        cursor_param = pag.get("cursor_param", "cursor")
        cursor = None
        while pages < max_pages:
            params = dict(base_params)
            if cursor:
                params[cursor_param] = cursor
            resp = send(params)
            recs = get_by_path(resp["json"], record_path) or []
            records.extend(recs)
            pages += 1
            cursor = get_by_path(resp["json"], cursor_path)
            if not cursor:
                break
    else:
        raise ValueError(f"未知的 pagination type：{ptype}")

    return {"records": records, "source": url, "pages_fetched": pages,
            "record_count": len(records)}


def main():
    ap = argparse.ArgumentParser(description="依 request spec 呼叫外部 API，輸出原始資料")
    ap.add_argument("--spec", required=True, help="request spec JSON 檔")
    ap.add_argument("--out", help="輸出檔（省略則印到 stdout）")
    args = ap.parse_args()

    if not Path(args.spec).is_file():
        print(f"[錯誤] 找不到 request spec 檔案：{args.spec}", file=sys.stderr)
        sys.exit(1)
    try:
        spec = json.loads(Path(args.spec).read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        print(f"[錯誤] JSON 解析失敗：{exc}", file=sys.stderr)
        sys.exit(1)

    try:
        sc.validate(spec, sc.load_schema(SPEC_SCHEMA), label="request spec")
        result = fetch(spec)
    except (sc.SpecValidationError, ValueError, KeyError, TypeError) as exc:
        print(f"[錯誤] {exc}", file=sys.stderr)
        sys.exit(1)
    except urllib.error.URLError as exc:
        print(f"[錯誤] 連線失敗：{exc}", file=sys.stderr)
        sys.exit(1)

    output = json.dumps(result, ensure_ascii=False, indent=2)
    if args.out:
        Path(args.out).write_text(output, encoding="utf-8")
        n = result.get("record_count") if isinstance(result, dict) else None
        print(f"已寫出 {args.out}" + (f"（{n} 筆、{result.get('pages_fetched')} 頁）" if n is not None else ""))
    else:
        print(output)


if __name__ == "__main__":
    main()
