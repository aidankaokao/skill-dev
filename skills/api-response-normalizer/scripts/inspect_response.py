#!/usr/bin/env python3
"""探測原始 API/DB 回傳的結構，幫助決定 mapping spec 的 record_path。

只依賴標準函式庫。輸出 JSON：
  - root_type：根層型別
  - top_level_keys：根為物件時的頂層鍵
  - arrays_found：所有陣列的位置與長度
  - record_path_candidates：其中「物件陣列」的候選 record_path（附 sample_keys）

用法:
    python inspect_response.py <原始回傳.json> [--max-depth 8]
"""
import argparse
import json
from pathlib import Path


def find_arrays(data, path="", found=None, max_depth=8):
    """走訪結構，記錄每個陣列的位置。只遞迴進物件（保證回報的路徑都是可用的 dot path）。"""
    if found is None:
        found = []
    if isinstance(data, list):
        item_types = sorted({type(x).__name__ for x in data[:50]})
        entry = {"path": path or "$", "length": len(data), "item_types": item_types}
        if data and isinstance(data[0], dict):
            entry["sample_keys"] = list(data[0].keys())
        found.append(entry)
        return found  # 不遞迴進陣列元素，避免產生無法用於 record_path 的索引式路徑
    if isinstance(data, dict) and max_depth > 0:
        for key, value in data.items():
            child = f"{path}.{key}" if path else str(key)
            find_arrays(value, child, found, max_depth - 1)
    return found


def main():
    ap = argparse.ArgumentParser(description="探測原始回傳結構，列出候選 record_path")
    ap.add_argument("raw", help="原始回傳 JSON 檔")
    ap.add_argument("--max-depth", type=int, default=8)
    args = ap.parse_args()

    data = json.loads(Path(args.raw).read_text(encoding="utf-8"))
    arrays = find_arrays(data, max_depth=args.max_depth)

    candidates = [a for a in arrays if "sample_keys" in a]
    candidates.sort(key=lambda a: a["length"], reverse=True)

    summary = {
        "root_type": type(data).__name__,
        "top_level_keys": list(data.keys()) if isinstance(data, dict) else None,
        "arrays_found": arrays,
        "record_path_candidates": [
            {"record_path": a["path"], "length": a["length"], "sample_keys": a["sample_keys"]}
            for a in candidates
        ],
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
