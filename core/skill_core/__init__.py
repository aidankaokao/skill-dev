"""skill_core：skill-dev 的標準資料契約（Canonical Dataset）與 spec 驗證核心。

所有 skill 的腳本都應以此為共用基礎：讀寫 Canonical Dataset、推斷型別/語意、驗證 spec。
"""
from .dataset import (
    DTYPES,
    SEMANTICS,
    CANONICAL_SCHEMA_PATH,
    build_schema,
    canonical_schema,
    infer_dtype,
    infer_semantic,
    load,
    make_dataset,
    save,
    validate_dataset,
)
from .expr import eval_expr, truthy
from .specs import SpecValidationError, load_schema, validate

__version__ = "0.2.0"

__all__ = [
    "eval_expr",
    "truthy",
    "DTYPES",
    "SEMANTICS",
    "CANONICAL_SCHEMA_PATH",
    "build_schema",
    "canonical_schema",
    "infer_dtype",
    "infer_semantic",
    "load",
    "make_dataset",
    "save",
    "validate_dataset",
    "SpecValidationError",
    "load_schema",
    "validate",
    "__version__",
]
