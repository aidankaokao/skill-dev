"""Canonical Dataset：讀寫、型別/語意推斷、驗證。

Canonical Dataset 是 skill-dev 各階段之間流動的標準資料契約：

    {
      "records": [ {"col": value, ...}, ... ],
      "schema":  [ {"name", "dtype", "semantic", "nullable"}, ... ],
      "meta":    {"source", "rows", "generated_at"}
    }

本模組只依賴標準函式庫；spec 驗證（validate_dataset）需要 jsonschema。
"""
from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path

from . import specs

# 基礎型別
DTYPES = ("number", "text", "datetime", "bool")

# 建議的語意型別字彙（開放集合，可自行擴充）
SEMANTICS = (
    "date", "datetime", "currency", "percentage", "id",
    "category", "email", "url", "phone", "boolean", "quantity", "text",
)

_DATETIME_FORMATS = (
    "%Y-%m-%d", "%Y/%m/%d", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S",
    "%Y/%m/%d %H:%M:%S", "%Y%m%d",
)

# 欄位名稱 -> 語意型別 的啟發式對照（含中英關鍵字）
_NAME_HINTS = (
    (("email", "e-mail", "信箱"), "email"),
    (("url", "link", "網址", "連結"), "url"),
    (("phone", "tel", "mobile", "電話", "手機"), "phone"),
    (("zip", "postal", "郵遞"), "id"),
    (("id", "編號", "代碼", "uuid"), "id"),
    (("price", "amount", "cost", "revenue", "sales", "金額", "價", "營收", "成本", "銷售"), "currency"),
    (("pct", "percent", "ratio", "rate", "率", "比例", "佔比"), "percentage"),
    (("date", "time", "日期", "時間", "年月", "時刻"), "date"),
    (("category", "type", "status", "group", "類別", "分類", "類型", "狀態", "群組"), "category"),
)

_DTYPE_TO_SEMANTIC = {
    "datetime": "datetime",
    "bool": "boolean",
    "number": "quantity",
    "text": "text",
}


# --------------------------------------------------------------------------- #
# 單一值的型別判斷
# --------------------------------------------------------------------------- #
def _is_empty(value) -> bool:
    return value is None or (isinstance(value, str) and value.strip() == "")


def _is_bool(value) -> bool:
    if isinstance(value, bool):
        return True
    if isinstance(value, str):
        return value.strip().lower() in {"true", "false", "yes", "no"}
    return False


def _is_number(value) -> bool:
    if isinstance(value, bool):  # bool 是 int 的子類，需先排除
        return False
    if isinstance(value, (int, float)):
        return True
    if isinstance(value, str):
        s = value.strip().replace(",", "")  # 容忍千分位
        if s == "":
            return False
        try:
            float(s)
            return True
        except ValueError:
            return False
    return False


def _is_datetime(value) -> bool:
    if not isinstance(value, str):
        return False
    s = value.strip()
    if not s:
        return False
    for fmt in _DATETIME_FORMATS:
        try:
            datetime.strptime(s, fmt)
            return True
        except ValueError:
            continue
    return False


# --------------------------------------------------------------------------- #
# 欄位層級的推斷
# --------------------------------------------------------------------------- #
def infer_dtype(values) -> str:
    """由一欄的值推斷基礎型別。判斷順序：bool -> number -> datetime -> text。"""
    non_empty = [v for v in values if not _is_empty(v)]
    if not non_empty:
        return "text"
    if all(_is_bool(v) for v in non_empty):
        return "bool"
    if all(_is_number(v) for v in non_empty):
        return "number"
    if all(_is_datetime(v) for v in non_empty):
        return "datetime"
    return "text"


def _tokens(low: str) -> set:
    """把欄位名切成 token（以非英數字元分隔），供精準比對用。"""
    return {t for t in re.split(r"[^a-z0-9]+", low) if t}


def _hint_matches(key: str, low: str, tokens: set) -> bool:
    """判斷某個名稱提示 key 是否命中欄位名 low。

    - 一律允許 token 完全比對（避免 'id' 誤中 'paid'）。
    - 非 ASCII（中文）key 以子字串比對（中文名少用分隔符）。
    - 較長的英文 key（>=5）才允許子字串比對。
    """
    if key in tokens:
        return True
    if not key.isascii() and key in low:
        return True
    if key.isascii() and len(key) >= 5 and key in low:
        return True
    return False


def infer_semantic(name: str, dtype: str) -> str:
    """由欄位名稱與基礎型別推斷語意型別。名稱提示優先，否則以 dtype 回退。

    注意：帶前導零的 id、電話、郵遞區號常被 dtype 判成 number，
    但名稱提示會把 semantic 標成 id/phone，保住「別當數字用」的意圖。
    """
    low = (name or "").lower()
    tokens = _tokens(low)
    for keys, sem in _NAME_HINTS:
        if any(_hint_matches(k, low, tokens) for k in keys):
            return sem
    return _DTYPE_TO_SEMANTIC.get(dtype, "text")


def _columns(records) -> list:
    """取所有記錄的欄位聯集，保留首次出現順序。"""
    seen: list = []
    for record in records:
        for key in record.keys():
            if key not in seen:
                seen.append(key)
    return seen


def build_schema(records) -> list:
    """由 records 推斷 schema 清單。"""
    schema = []
    for col in _columns(records):
        values = [record.get(col) for record in records]
        dtype = infer_dtype(values)
        nullable = any((col not in record) or _is_empty(record.get(col)) for record in records)
        schema.append({
            "name": col,
            "dtype": dtype,
            "semantic": infer_semantic(col, dtype),
            "nullable": nullable,
        })
    return schema


# --------------------------------------------------------------------------- #
# 組裝 / 讀寫 / 驗證
# --------------------------------------------------------------------------- #
def make_dataset(records, *, source=None, generated_at=None) -> dict:
    """由一批 records 組出完整的 Canonical Dataset。

    generated_at 建議由外部帶入（例如 pipeline 的固定時間戳）；未提供時以現在時間填入。
    """
    return {
        "records": list(records),
        "schema": build_schema(records),
        "meta": {
            "source": source,
            "rows": len(records),
            "generated_at": generated_at or datetime.now().isoformat(timespec="seconds"),
        },
    }


def load(path) -> dict:
    """從 JSON 檔載入一個 Canonical Dataset。"""
    return json.loads(Path(path).read_text(encoding="utf-8"))


def save(dataset: dict, path) -> None:
    """把 Canonical Dataset 寫成 JSON 檔（UTF-8、縮排）。"""
    Path(path).write_text(
        json.dumps(dataset, ensure_ascii=False, indent=2), encoding="utf-8"
    )


CANONICAL_SCHEMA_PATH = Path(__file__).parent / "schemas" / "canonical_dataset.schema.json"


def canonical_schema() -> dict:
    """載入 Canonical Dataset 的 JSON Schema。"""
    return specs.load_schema(CANONICAL_SCHEMA_PATH)


def validate_dataset(dataset: dict) -> dict:
    """驗證一個物件是否符合 Canonical Dataset 契約，不符合時拋出 SpecValidationError。"""
    specs.validate(dataset, canonical_schema(), label="canonical dataset")
    return dataset
