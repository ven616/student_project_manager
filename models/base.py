"""模型层的公共工具：数据库行 -> 实体字段的安全转换。

数据库字段可能为 NULL，而界面层希望拿到确定的默认值（空串 / 0），
这里集中处理，避免每个模型重复写 ``or ""``。
"""

from __future__ import annotations

from typing import Any


def row_to_dict(row: Any) -> dict[str, Any]:
    """把一行查询结果转换成普通字典。

    :param row: ``sqlite3.Row`` 对象（也兼容 dict 等映射类型）
    :return: 列名到值的字典；无法转换时返回空字典
    """
    if row is None:
        return {}
    if isinstance(row, dict):
        return dict(row)
    try:
        return dict(row)          # sqlite3.Row 支持直接转 dict
    except (TypeError, ValueError):
        return {}


def to_text(value: Any) -> str:
    """把字段值转成字符串，``None`` 统一转成空串。"""
    return "" if value is None else str(value)


def to_int(value: Any, default: int = 0) -> int:
    """把字段值转成整数，无法转换时返回 ``default``。"""
    if value is None:
        return default
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def to_float(value: Any, default: float = 0.0) -> float:
    """把字段值转成浮点数，无法转换时返回 ``default``。"""
    if value is None:
        return default
    try:
        return float(value)
    except (TypeError, ValueError):
        return default