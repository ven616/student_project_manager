"""学生业务逻辑：增删改查、按学号查询、按姓名模糊查询。"""

from __future__ import annotations

import logging
import sqlite3
from typing import List, Optional

from models.student import Student
from utils.validators import is_valid_name, is_valid_student_id, normalize_text

logger = logging.getLogger(__name__)

_STUDENT_COLUMNS: str = "student_id, name, class_name, email, phone"


def add_student(conn: sqlite3.Connection, student: Student) -> bool:
    """新增学生。"""
    if not is_valid_student_id(student.student_id) or not is_valid_name(student.name):
        logger.warning("新增学生失败：学号或姓名为空/非法")
        return False
    sql = f"INSERT INTO students ({_STUDENT_COLUMNS}) VALUES (?, ?, ?, ?, ?)"
    try:
        conn.execute(
            sql,
            (
                normalize_text(student.student_id),
                normalize_text(student.name),
                normalize_text(student.class_name),
                normalize_text(student.email),
                normalize_text(student.phone),
            ),
        )
        conn.commit()
        return True
    except sqlite3.IntegrityError as exc:
        conn.rollback()
        logger.warning("新增学生失败：学号已存在（%s）", exc)
        return False
    except sqlite3.Error as exc:
        conn.rollback()
        logger.error("新增学生失败：数据库错误 %s", exc)
        return False


def update_student(conn: sqlite3.Connection, student: Student) -> bool:
    """修改学生信息。"""
    if not is_valid_student_id(student.student_id) or not is_valid_name(student.name):
        logger.warning("修改学生失败：学号或姓名非法")
        return False
    sql = (
        "UPDATE students SET name = ?, class_name = ?, email = ?, phone = ? "
        "WHERE student_id = ?"
    )
    try:
        cur = conn.execute(
            sql,
            (
                normalize_text(student.name),
                normalize_text(student.class_name),
                normalize_text(student.email),
                normalize_text(student.phone),
                normalize_text(student.student_id),
            ),
        )
        conn.commit()
        if cur.rowcount == 0:
            logger.warning("修改学生失败：学号 %s 不存在", student.student_id)
            return False
        return True
    except sqlite3.Error as exc:
        conn.rollback()
        logger.error("修改学生失败：数据库错误 %s", exc)
        return False


def delete_student(conn: sqlite3.Connection, student_id: str) -> bool:
    """删除学生（级联删除其选题与成绩）。"""
    try:
        cur = conn.execute(
            "DELETE FROM students WHERE student_id = ?", (normalize_text(student_id),)
        )
        conn.commit()
        if cur.rowcount == 0:
            logger.warning("删除学生失败：学号 %s 不存在", student_id)
            return False
        return True
    except sqlite3.Error as exc:
        conn.rollback()
        logger.error("删除学生失败：数据库错误 %s", exc)
        return False


def get_student(conn: sqlite3.Connection, student_id: str) -> Optional[Student]:
    """按学号查询单个学生（cli.py 调用的函数名）。"""
    sql = f"SELECT {_STUDENT_COLUMNS} FROM students WHERE student_id = ?"
    try:
        row = conn.execute(sql, (normalize_text(student_id),)).fetchone()
        return Student.from_row(row) if row is not None else None
    except sqlite3.Error as exc:
        logger.error("查询学生失败：数据库错误 %s", exc)
        return None


# 兼容你之前测试或其它地方可能调用的别名
get_student_by_id = get_student


def search_students_by_name(conn: sqlite3.Connection, keyword: str) -> List[Student]:
    """按姓名模糊查询学生。"""
    keyword = normalize_text(keyword)
    sql = f"SELECT {_STUDENT_COLUMNS} FROM students"
    params: tuple[str, ...] = ()
    if keyword:
        sql += " WHERE name LIKE ?"
        params = (f"%{keyword}%",)
    sql += " ORDER BY student_id"
    try:
        rows = conn.execute(sql, params).fetchall()
        return [Student.from_row(row) for row in rows]
    except sqlite3.Error as exc:
        logger.error("模糊查询学生失败：数据库错误 %s", exc)
        return []


def list_students(conn: sqlite3.Connection) -> List[Student]:
    """查询全部学生，按学号排序。"""
    sql = f"SELECT {_STUDENT_COLUMNS} FROM students ORDER BY student_id"
    try:
        rows = conn.execute(sql).fetchall()
        return [Student.from_row(row) for row in rows]
    except sqlite3.Error as exc:
        logger.error("查询学生列表失败：数据库错误 %s", exc)
        return []