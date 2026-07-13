"""Spec 驗證：所有 skill 共用的「LLM 產出的 spec 先驗證再執行」機制。

每個 skill 會在自己的資料夾提供一份 JSON Schema（例如 references/transform-spec-schema.json），
腳本執行前用本模組的 validate() 檢查 LLM 填出來的 spec，壞 spec 會「大聲失敗」可重試。
"""
from __future__ import annotations

import json
from pathlib import Path


class SpecValidationError(ValueError):
    """spec / dataset 不符合對應 JSON Schema 時拋出。"""


def load_schema(path) -> dict:
    """從檔案載入一份 JSON Schema。"""
    return json.loads(Path(path).read_text(encoding="utf-8"))


def validate(instance, schema: dict, *, label: str = "spec"):
    """用 JSON Schema 驗證 instance；不合法時彙整所有錯誤後拋出 SpecValidationError。

    需要 jsonschema 套件（pip install jsonschema）。
    """
    try:
        import jsonschema
    except ImportError as exc:  # pragma: no cover - 環境相依
        raise RuntimeError(
            "spec 驗證需要 jsonschema，請先安裝：pip install jsonschema"
        ) from exc

    validator = jsonschema.Draft7Validator(schema)
    errors = sorted(validator.iter_errors(instance), key=lambda e: list(e.path))
    if errors:
        lines = []
        for err in errors:
            location = "/".join(str(p) for p in err.path) or "(root)"
            lines.append(f"  - {location}: {err.message}")
        raise SpecValidationError(f"{label} 驗證失敗：\n" + "\n".join(lines))
    return instance
