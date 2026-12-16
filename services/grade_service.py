"""成绩业务逻辑：录入、修改、删除与查询。

一条成绩由「项目 + 学生」唯一确定。写入前校验分数区间（0~100），
并保证学生确实参与了该项目，避免出现"给未选题的学生打分"的脏数据。

约定与 ``student_service`` 一致：连接由调用方传入，SQL 全部参数化，
写操作返回布尔值，异常统一捕获并记录日志。
"""

from __future__ import annotations

import logging
import sqlite3
from typing import List, Optional

from models.grade import Grade
from utils.validators import is_valid_score, normalize_text

logger = logging.getLogger(__name__)

_GRADE_COLUMNS: str = "project_id, student_id, score, comment"


def _enrolled(conn: sqlite3.Connection, project_id: int, student_id: str) -> bool:
    """判断学生是否参与了指定项目（内部辅助）。"""
    row: Optional[sqlite3.Row] = conn.execute(
        "SELECT 1 FROM enrollments WHERE project_id = ? AND student_id = ?",
        (project_id, normalize_text(student_id)),
    ).fetchone()
    return row is not None


def add_grade(conn: sqlite3.Connection, grade: Grade) -> bool:
    """录入一条成绩。

    :param conn: 数据库连接
    :param grade: 成绩实体（项目 + 学生 + 分数 + 评语）
    :return: 成功返回 ``True``；分数非法、未选题或重复录入返回 ``False``
    """
    if not is_valid_score(grade.score):
        logger.warning("录入成绩失败：分数非法 -> %r", grade.score)
        return False
    try:
        if not _enrolled(conn, grade.project_id, grade.student_id):
            logger.warning(
                "录入成绩失败：学生 %s 未参与项目 %s", grade.student_id, grade.project_id
            )
            return False
    except sqlite3.Error as exc:
        logger.error("录入成绩失败：校验选题时数据库错误 %s", exc)
        return False

    sql: str = (
        "INSERT INTO grades (project_id, student_id, score, comment) "
        "VALUES (?, ?, ?, ?)"
    )
    try:
        conn.execute(
            sql,
            (
                grade.project_id,
                normalize_text(grade.student_id),
                float(grade.score),
                normalize_text(grade.comment),
            ),
        )
        conn.commit()
        return True
    except sqlite3.IntegrityError as exc:
        conn.rollback()
        logger.warning("录入成绩失败：重复录入或约束冲突（%s）", exc)
        return False
    except sqlite3.Error as exc:
        conn.rollback()
        logger.error("录入成绩失败：数据库错误 %s", exc)
        return False


def update_grade(conn: sqlite3.Connection, grade: Grade) -> bool:
    """修改已有成绩（按 项目 + 学生 定位）。"""
    if not is_valid_score(grade.score):
        logger.warning("修改成绩失败：分数非法 -> %r", grade.score)
        return False
    sql: str = (
        "UPDATE grades SET score = ?, comment = ? "
        "WHERE project_id = ? AND student_id = ?"
    )
    try:
        cursor: sqlite3.Cursor = conn.execute(
            sql,
            (
                float(grade.score),
                normalize_text(grade.comment),
                grade.project_id,
                normalize_text(grade.student_id),
            ),
        )
        conn.commit()
        if cursor.rowcount == 0:
            logger.warning(
                "修改成绩失败：项目 %s 下学号 %s 无成绩记录",
                grade.project_id,
                grade.student_id,
            )
            return False
        return True
    except sqlite3.IntegrityError as exc:
        conn.rollback()
        logger.warning("修改成绩失败：约束冲突（%s）", exc)
        return False
    except sqlite3.Error as exc:
        conn.rollback()
        logger.error("修改成绩失败：数据库错误 %s", exc)
        return False


def delete_grade(conn: sqlite3.Connection, project_id: int, student_id: str) -> bool:
    """删除一条成绩。"""
    try:
        cursor: sqlite3.Cursor = conn.execute(
            "DELETE FROM grades WHERE project_id = ? AND student_id = ?",
            (project_id, normalize_text(student_id)),
        )
        conn.commit()
        if cursor.rowcount == 0:
            logger.warning(
                "删除成绩失败：项目 %s 下学号 %s 无成绩记录", project_id, student_id
            )
            return False
        return True
    except sqlite3.Error as exc:
        conn.rollback()
        logger.error("删除成绩失败：数据库错误 %s", exc)
        return False


def get_grade(
    conn: sqlite3.Connection, project_id: int, student_id: str
) -> Optional[Grade]:
    """按「项目 + 学生」查询单条成绩。"""
    sql: str = (
        f"SELECT {_GRADE_COLUMNS} FROM grades "
        "WHERE project_id = ? AND student_id = ?"
    )
    try:
        row: Optional[sqlite3.Row] = conn.execute(
            sql, (project_id, normalize_text(student_id))
        ).fetchone()
    except sqlite3.Error as exc:
        logger.error("查询成绩失败：数据库错误 %s", exc)
        return None
    return Grade.from_row(row) if row is not None else None


def list_grades(
    conn: sqlite3.Connection, project_id: int | None = None, student_id: str = ""
) -> List[Grade]:
    """查询成绩列表，可按项目和学号筛选（两者可组合）。

    :param conn: 数据库连接
    :param project_id: 项目编号筛选，``None`` 表示不限制
    :param student_id: 学号筛选，空串表示不限制
    :return: 成绩实体列表，按项目号、学号排序
    """
    conditions: list[str] = []
    params: list[object] = []
    if project_id is not None:
        conditions.append("project_id = ?")
        params.append(project_id)
    if normalize_text(student_id):
        conditions.append("student_id = ?")
        params.append(normalize_text(student_id))
    where: str = f" WHERE {' AND '.join(conditions)}" if conditions else ""
    sql: str = (
        f"SELECT {_GRADE_COLUMNS} FROM grades{where} "
        "ORDER BY project_id, student_id"
    )
    try:
        rows: list[sqlite3.Row] = conn.execute(sql, tuple(params)).fetchall()
    except sqlite3.Error as exc:
        logger.error("查询成绩列表失败：数据库错误 %s", exc)
        return []
    return [Grade.from_row(row) for row in rows]


def list_ungraded_members(conn: sqlite3.Connection, project_id: int) -> list[str]:
    """列出某项目中尚未录入成绩的学号，便于教师补录。

    :param conn: 数据库连接
    :param project_id: 项目编号
    :return: 未录成绩的学号列表
    """
    sql: str = (
        "SELECT e.student_id FROM enrollments AS e "
        "WHERE e.project_id = ? AND NOT EXISTS ("
        "  SELECT 1 FROM grades AS g "
        "  WHERE g.project_id = e.project_id AND g.student_id = e.student_id"
        ") ORDER BY e.student_id"
    )
    try:
        rows: list[sqlite3.Row] = conn.execute(sql, (project_id,)).fetchall()
    except sqlite3.Error as exc:
        logger.error("查询未录成绩成员失败：数据库错误 %s", exc)
        return []
    return [str(row["student_id"]) for row in rows]
