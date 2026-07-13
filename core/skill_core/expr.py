"""安全運算式求值：在「一列資料」上對一段運算式求值（供 filter/derive/alert 條件用）。

只允許算術、比較、布林、三元運算與白名單函式，不能存取檔案、匯入模組或呼叫任意函式。
欄名可直接引用（含 dotted 如 customer.tier），或用 col('欄名')。
"""
from __future__ import annotations

import ast
import operator

_BINOPS = {
    ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
    ast.Div: operator.truediv, ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod, ast.Pow: operator.pow,
}
_CMPOPS = {
    ast.Eq: operator.eq, ast.NotEq: operator.ne, ast.Lt: operator.lt,
    ast.LtE: operator.le, ast.Gt: operator.gt, ast.GtE: operator.ge,
}


def _is_empty(value):
    return value is None or (isinstance(value, str) and value.strip() == "")


def truthy(value):
    """把運算式結果轉成布林（None 視為 False）。"""
    return value is not None and bool(value)


def _coalesce(*args):
    for a in args:
        if not _is_empty(a):
            return a
    return None


def _safe_num(func):
    def wrapped(x):
        try:
            return func(x)
        except (TypeError, ValueError):
            return None
    return wrapped


_FUNCS = {
    "abs": lambda x: abs(x) if x is not None else None,
    "min": min, "max": max,
    "round": lambda x, n=0: round(x, n) if x is not None else None,
    "len": lambda x: len(x) if x is not None else None,
    "str": lambda x: "" if x is None else str(x),
    "int": _safe_num(int), "float": _safe_num(float),
    "lower": lambda s: s.lower() if isinstance(s, str) else s,
    "upper": lambda s: s.upper() if isinstance(s, str) else s,
    "coalesce": _coalesce,
    "contains": lambda s, sub: (sub in s) if isinstance(s, str) else False,
    "startswith": lambda s, p: s.startswith(p) if isinstance(s, str) else False,
    "endswith": lambda s, p: s.endswith(p) if isinstance(s, str) else False,
    "is_null": lambda x: _is_empty(x),
}


def _dotted_name(node):
    parts = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if isinstance(node, ast.Name):
        parts.append(node.id)
        return ".".join(reversed(parts))
    return None


def _avail(row):
    keys = "、".join(str(k) for k in row.keys())
    return keys or "（此列無欄位）"


def _eval(node, row):
    if isinstance(node, ast.Constant):
        return node.value
    if isinstance(node, ast.Name):
        if node.id in row:
            return row[node.id]
        raise ValueError(f"運算式參照了未知的欄位或名稱：{node.id}。可用欄位：{_avail(row)}")
    if isinstance(node, ast.Attribute):
        dotted = _dotted_name(node)
        if dotted is not None and dotted in row:
            return row[dotted]
        raise ValueError(f"運算式參照了未知的欄位：{dotted}。可用欄位：{_avail(row)}")
    if isinstance(node, ast.UnaryOp):
        v = _eval(node.operand, row)
        if isinstance(node.op, ast.USub):
            return None if v is None else -v
        if isinstance(node.op, ast.UAdd):
            return v
        if isinstance(node.op, ast.Not):
            return not truthy(v)
        raise ValueError("不支援的一元運算子")
    if isinstance(node, ast.BinOp):
        op = _BINOPS.get(type(node.op))
        if op is None:
            raise ValueError("不支援的運算子")
        left, right = _eval(node.left, row), _eval(node.right, row)
        if left is None or right is None:
            return None
        try:
            return op(left, right)
        except (TypeError, ZeroDivisionError):
            return None
    if isinstance(node, ast.BoolOp):
        values = [_eval(v, row) for v in node.values]
        if isinstance(node.op, ast.And):
            return all(truthy(v) for v in values)
        return any(truthy(v) for v in values)
    if isinstance(node, ast.Compare):
        left = _eval(node.left, row)
        for op_node, comp in zip(node.ops, node.comparators):
            right = _eval(comp, row)
            func = _CMPOPS.get(type(op_node))
            if func is None:
                raise ValueError("不支援的比較運算子")
            if isinstance(op_node, (ast.Eq, ast.NotEq)):
                res = func(left, right)
            elif left is None or right is None:
                res = False
            else:
                try:
                    res = func(left, right)
                except TypeError:
                    res = func(str(left), str(right))
            if not res:
                return False
            left = right
        return True
    if isinstance(node, ast.IfExp):
        return _eval(node.body, row) if truthy(_eval(node.test, row)) else _eval(node.orelse, row)
    if isinstance(node, ast.Call):
        if isinstance(node.func, ast.Name) and node.func.id == "col":
            if len(node.args) != 1 or not isinstance(node.args[0], ast.Constant):
                raise ValueError("col() 需要一個字串欄位名")
            name = node.args[0].value
            if name not in row:
                raise ValueError(f"col() 參照了未知的欄位：{name}。可用欄位：{_avail(row)}")
            return row[name]
        if not isinstance(node.func, ast.Name) or node.func.id not in _FUNCS:
            raise ValueError("只允許呼叫白名單函式或 col()")
        if node.keywords:
            raise ValueError("函式不支援關鍵字參數")
        try:
            return _FUNCS[node.func.id](*[_eval(a, row) for a in node.args])
        except (TypeError, ValueError):
            return None
    raise ValueError(f"不支援的運算式節點：{type(node).__name__}")


def eval_expr(expr, row):
    """在 row（欄位->值的 dict）上對 expr 求值。語法錯誤或參照未知欄位時拋 ValueError。"""
    if not isinstance(expr, str):
        raise ValueError(f"運算式必須是字串，收到 {type(expr).__name__}")
    try:
        tree = ast.parse(expr, mode="eval")
    except SyntaxError as exc:
        raise ValueError(f"運算式語法錯誤：{expr!r}（{exc.msg}）")
    return _eval(tree.body, row)
