"""输入校验工具。

服务层在做任何数据库操作之前先调用这里的函数，
把"用户输入是否合法"和"数据库是否操作成功"两件事分开。
"""

from __future__ import annotations

from datetime import date

# 组内角色取值（与 schema.sql 中的 CHECK 约束保持一致）
ROLE_CHOICES: tuple[str, ...] = ("组长", "组员")

# 项目状态取值（与 schema.sql 中 projects.status 的 CHECK 约束保持一致）
PROJECT_STATUS_CHOICES: tuple[str, ...] = ("未开始", "进行中", "已结束")

# 任务状态取值（与 schema.sql 中 tasks.status 的 CHECK 约束保持一致）
TASK_STATUS_CHOICES: tuple[str, ...] = ("未开始", "进行中", "已完成")

# 学号最大长度，防止误粘贴超长文本
MAX_STUDENT_ID_LENGTH: int = 32

# 分数区间
MIN_SCORE: float = 0.0
MAX_SCORE: float = 100.0


def normalize_text(value: str | None) -> str:
    """去掉首尾空白，``None`` 视为空串。

    :param value: 原始文本
    :return: 清理后的文本
    """
    return "" if value is None else str(value).strip()


def is_blank(value: str | None) -> bool:
    """判断文本是否为空（含全是空白字符的情况）。

    :param value: 待判断的文本
    :return: 为空返回 ``True``
    """
    return normalize_text(value) == ""


def is_valid_student_id(value: str | None) -> bool:
    """校验学号：不能为空，且长度不超过 32。

    :param value: 学号
    :return: 合法返回 ``True``
    """
    text: str = normalize_text(value)
    if not text:
        return False
    return len(text) <= MAX_STUDENT_ID_LENGTH


def is_valid_name(value: str | None) -> bool:
    """校验姓名：不能为空。

    :param value: 姓名
    :return: 合法返回 ``True``
    """
    return not is_blank(value)


def is_valid_score(value: object) -> bool:
    """校验分数：必须是数字，且落在 ``0 ~ 100`` 闭区间内。

    :param value: 待校验的分数（int / float / 数字字符串）
    :return: 合法返回 ``True``
    """
    # bool 是 int 的子类，需要单独排除，避免 True 被当成 1 分
    if isinstance(value, bool):
        return False
    try:
        score: float = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return False
    return MIN_SCORE <= score <= MAX_SCORE


def is_valid_capacity(value: object) -> bool:
    """校验名额：必须是非负整数，``0`` 表示不限。

    :param value: 待校验的名额
    :return: 合法返回 ``True``
    """
    if isinstance(value, bool):
        return False
    try:
        capacity: int = int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return False
    return capacity >= 0


def is_valid_role(value: str | None) -> bool:
    """校验组内角色是否为 ``组长`` / ``组员``。

    :param value: 角色名称
    :return: 合法返回 ``True``
    """
    return normalize_text(value) in ROLE_CHOICES


def is_valid_project_status(value: str | None) -> bool:
    """校验项目状态是否为允许取值之一。

    :param value: 状态名称
    :return: 合法返回 ``True``
    """
    return normalize_text(value) in PROJECT_STATUS_CHOICES


def is_valid_task_status(value: str | None) -> bool:
    """校验任务状态是否为允许取值之一。

    :param value: 状态名称
    :return: 合法返回 ``True``
    """
    return normalize_text(value) in TASK_STATUS_CHOICES


def is_valid_date(value: str | None, allow_blank: bool = True) -> bool:
    """校验日期是否为合法的 ``YYYY-MM-DD``。

    空串在 ``allow_blank=True``（默认）时视为合法，表示"无期限"；
    数据库里的 ``YYYY-MM-DD HH:MM:SS`` 形式只取日期部分比较宽松处理。

    :param value: 日期文本
    :param allow_blank: 是否允许空串
    :return: 合法返回 ``True``
    """
    text: str = normalize_text(value)
    if not text:
        return allow_blank
    try:
        date.fromisoformat(text[:10])
    except (TypeError, ValueError):
        return False
    return True
