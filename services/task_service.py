"""任务与进度跟踪业务逻辑。

覆盖任务的增删改查、状态流转（未开始 / 进行中 / 已完成）与逾期提示。
状态流转遵循 ``models.task.TASK_STATUS_TRANSITIONS`` 的限制，
避免从"已完成"被随意改回而丢失进度语义。

约定与其它 service 一致：连接由调用方传入，SQL 全部参数化，
写操作返回布尔值，异常统一捕获并记录日志。
"""

from __future__ import annotations

import logging
import sqlite3
from datetime import date
from typing import List, Optional

from models.task import TASK_STATUS_CHOICES, TASK_STATUS_TRANSITIONS, Task
from utils.validators import (
    is_valid_date,
    is_valid_student_id,
    is_valid_task_status,
    normalize_text,
)

logger = logging.getLogger(__name__)

_TASK_COLUMNS: str = (
    "task_id, project_id, title, description, assignee_id, deadline, status"
)


def _project_exists(conn: sqlite3.Connection, project_id: int) -> bool:
    """内部辅助：项目是否存在。"""
    row: Optional[sqlite3.Row] = conn.execute(
        "SELECT 1 FROM projects WHERE project_id = ?", (project_id,)
    ).fetchone()
    return row is not None


def _student_exists(conn: sqlite3.Connection, student_id: str) -> bool:
    """内部辅助：学生是否存在（空串表示未分配，视为合法）。"""
    if not student_id:
        return True
    row: Optional[sqlite3.Row] = conn.execute(
        "SELECT 1 FROM students WHERE student_id = ?", (normalize_text(student_id),)
    ).fetchone()
    return row is not None


def add_task(conn: sqlite3.Connection, task: Task) -> bool:
    """新增任务。

    :param conn: 数据库连接
    :param task: 任务实体（``task_id`` 由数据库自增生成）
    :return: 成功返回 ``True``；标题为空、项目不存在、日期/状态非法等返回 ``False``
    """
    if not normalize_text(task.title):
        logger.warning("新增任务失败：任务标题为空")
        return False
    if not is_valid_date(task.deadline):
        logger.warning("新增任务失败：截止日期格式非法 -> %r", task.deadline)
        return False
    status: str = normalize_text(task.status) or "未开始"
    if not is_valid_task_status(status):
        logger.warning(
            "新增任务失败：状态非法 -> %r，可选 %s", status, TASK_STATUS_CHOICES
        )
        return False

    try:
        if not _project_exists(conn, task.project_id):
            logger.warning("新增任务失败：项目 %s 不存在", task.project_id)
            return False
        if not _student_exists(conn, task.assignee_id):
            logger.warning("新增任务失败：负责人 %s 不存在", task.assignee_id)
            return False
    except sqlite3.Error as exc:
        logger.error("新增任务失败：校验时数据库错误 %s", exc)
        return False

    sql: str = (
        "INSERT INTO tasks (project_id, title, description, assignee_id, deadline, status) "
        "VALUES (?, ?, ?, ?, ?, ?)"
    )
    try:
        conn.execute(
            sql,
            (
                task.project_id,
                normalize_text(task.title),
                normalize_text(task.description),
                normalize_text(task.assignee_id) or None,  # 空串存 NULL，避免外键约束失败
                normalize_text(task.deadline),
                status,
            ),
        )
        conn.commit()
        return True
    except sqlite3.Error as exc:
        conn.rollback()
        logger.error("新增任务失败：数据库错误 %s", exc)
        return False


def update_task(conn: sqlite3.Connection, task: Task) -> bool:
    """修改任务的基本信息（不含状态，状态请用 ``set_task_status``）。"""
    if task.task_id <= 0:
        logger.warning("修改任务失败：任务编号非法 -> %r", task.task_id)
        return False
    if not normalize_text(task.title):
        logger.warning("修改任务失败：任务标题为空")
        return False
    if not is_valid_date(task.deadline):
        logger.warning("修改任务失败：截止日期格式非法 -> %r", task.deadline)
        return False
    try:
        if not _student_exists(conn, task.assignee_id):
            logger.warning("修改任务失败：负责人 %s 不存在", task.assignee_id)
            return False
    except sqlite3.Error as exc:
        logger.error("修改任务失败：校验时数据库错误 %s", exc)
        return False

    sql: str = (
        "UPDATE tasks SET title = ?, description = ?, assignee_id = ?, deadline = ? "
        "WHERE task_id = ?"
    )
    try:
        cursor: sqlite3.Cursor = conn.execute(
            sql,
            (
                normalize_text(task.title),
                normalize_text(task.description),
                normalize_text(task.assignee_id) or None,  # 空串存 NULL，避免外键约束失败
                normalize_text(task.deadline),
                task.task_id,
            ),
        )
        conn.commit()
        if cursor.rowcount == 0:
            logger.warning("修改任务失败：编号 %s 不存在", task.task_id)
            return False
        return True
    except sqlite3.Error as exc:
        conn.rollback()
        logger.error("修改任务失败：数据库错误 %s", exc)
        return False


def delete_task(conn: sqlite3.Connection, task_id: int) -> bool:
    """删除任务。"""
    try:
        cursor: sqlite3.Cursor = conn.execute(
            "DELETE FROM tasks WHERE task_id = ?", (task_id,)
        )
        conn.commit()
        if cursor.rowcount == 0:
            logger.warning("删除任务失败：编号 %s 不存在", task_id)
            return False
        return True
    except sqlite3.Error as exc:
        conn.rollback()
        logger.error("删除任务失败：数据库错误 %s", exc)
        return False


def get_task(conn: sqlite3.Connection, task_id: int) -> Optional[Task]:
    """按编号查询单个任务。"""
    sql: str = f"SELECT {_TASK_COLUMNS} FROM tasks WHERE task_id = ?"
    try:
        row: Optional[sqlite3.Row] = conn.execute(sql, (task_id,)).fetchone()
    except sqlite3.Error as exc:
        logger.error("查询任务失败：数据库错误 %s", exc)
        return None
    return Task.from_row(row) if row is not None else None


def list_tasks(
    conn: sqlite3.Connection,
    project_id: int | None = None,
    status: str = "",
) -> List[Task]:
    """查询任务列表，可按项目与状态筛选。

    :param conn: 数据库连接
    :param project_id: 项目编号，``None`` 表示不限制
    :param status: 状态关键词，空串表示不限制
    :return: 任务实体列表，按截止日期、编号排序
    """
    conditions: list[str] = []
    params: list[object] = []
    if project_id is not None:
        conditions.append("project_id = ?")
        params.append(project_id)
    if normalize_text(status):
        conditions.append("status = ?")
        params.append(normalize_text(status))
    where: str = f" WHERE {' AND '.join(conditions)}" if conditions else ""
    sql: str = (
        f"SELECT {_TASK_COLUMNS} FROM tasks{where} "
        "ORDER BY CASE WHEN deadline = '' THEN 1 ELSE 0 END, deadline, task_id"
    )
    try:
        rows: list[sqlite3.Row] = conn.execute(sql, tuple(params)).fetchall()
    except sqlite3.Error as exc:
        logger.error("查询任务列表失败：数据库错误 %s", exc)
        return []
    return [Task.from_row(row) for row in rows]


def set_task_status(conn: sqlite3.Connection, task_id: int, status: str) -> bool:
    """流转任务状态，按 ``TASK_STATUS_TRANSITIONS`` 校验合法性。

    :param conn: 数据库连接
    :param task_id: 任务编号
    :param status: 目标状态
    :return: 成功返回 ``True``；状态非法、任务不存在或不允许该流转时返回 ``False``
    """
    target: str = normalize_text(status)
    if not is_valid_task_status(target):
        logger.warning(
            "流转任务状态失败：状态非法 -> %r，可选 %s", status, TASK_STATUS_CHOICES
        )
        return False

    task: Optional[Task] = get_task(conn, task_id)
    if task is None:
        logger.warning("流转任务状态失败：编号 %s 不存在", task_id)
        return False
    if target == task.status:
        return True                      # 幂等：目标与当前一致，直接视为成功
    allowed: tuple[str, ...] = TASK_STATUS_TRANSITIONS.get(task.status, ())
    if target not in allowed:
        logger.warning(
            "流转任务状态失败：不允许 %s -> %s（可选 %s）",
            task.status,
            target,
            allowed or "无",
        )
        return False

    try:
        cursor: sqlite3.Cursor = conn.execute(
            "UPDATE tasks SET status = ? WHERE task_id = ?", (target, task_id)
        )
        conn.commit()
        return cursor.rowcount > 0
    except sqlite3.Error as exc:
        conn.rollback()
        logger.error("流转任务状态失败：数据库错误 %s", exc)
        return False


def list_overdue_tasks(
    conn: sqlite3.Connection, today: date | None = None
) -> List[Task]:
    """列出所有逾期任务（未完成且截止日期早于参考日期）。

    :param conn: 数据库连接
    :param today: 参考日期，默认取当天；传入固定日期便于测试
    :return: 逾期任务列表，按截止日期排序
    """
    reference: date = today if today is not None else date.today()
    cutoff: str = reference.isoformat()
    # 用 SQL 先粗筛，再由模型逐条精确判断，避免非法日期字符串导致比较异常
    sql: str = (
        f"SELECT {_TASK_COLUMNS} FROM tasks "
        "WHERE status != '已完成' AND deadline != '' AND deadline < ? "
        "ORDER BY deadline, task_id"
    )
    try:
        rows: list[sqlite3.Row] = conn.execute(sql, (cutoff,)).fetchall()
    except sqlite3.Error as exc:
        logger.error("查询逾期任务失败：数据库错误 %s", exc)
        return []
    tasks: list[Task] = [Task.from_row(row) for row in rows]
    return [task for task in tasks if task.is_overdue(reference)]
