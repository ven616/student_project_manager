"""项目业务逻辑：增删改查、按条件筛选、学生选题、组内角色维护。

约定与 ``student_service`` 一致：外部传入连接、参数化查询、
写操作返回布尔值、异常统一捕获并记日志。
"""

from __future__ import annotations

import logging
import sqlite3

from models.project import Project
from models.student import Student
from utils.validators import (
    PROJECT_STATUS_CHOICES,
    ROLE_CHOICES,
    is_valid_capacity,
    is_valid_date,
    is_valid_name,
    is_valid_project_status,
    is_valid_role,
    is_valid_student_id,
    normalize_text,
)

logger = logging.getLogger(__name__)

# 组内角色常量，避免业务代码里散落字符串
ROLE_LEADER: str = "组长"
ROLE_MEMBER: str = "组员"

# 项目基础字段列表，查询语句统一使用，避免重复书写
_PROJECT_COLUMNS: str = (
    "project_id, title, description, teacher, deadline, capacity, status"
)


# ----------------------------------------------------------------------
# 项目：增
# ----------------------------------------------------------------------
def add_project(conn: sqlite3.Connection, project: Project) -> bool:
    """新增项目。

    :param conn: 数据库连接
    :param project: 待新增的项目实体（``project_id`` 由数据库自增生成）
    :return: 新增成功返回 ``True``，名称/指导教师为空或名额非法返回 ``False``
    """
    if not is_valid_name(project.title):
        logger.warning("新增项目失败：项目名称为空")
        return False
    if not is_valid_name(project.teacher):
        logger.warning("新增项目失败：指导教师为空")
        return False
    if not is_valid_capacity(project.capacity):
        logger.warning("新增项目失败：名额非法 -> %r", project.capacity)
        return False
    if not is_valid_date(project.deadline):
        logger.warning("新增项目失败：截止日期格式非法 -> %r", project.deadline)
        return False
    status: str = normalize_text(project.status) or "进行中"
    if not is_valid_project_status(status):
        logger.warning(
            "新增项目失败：状态非法 -> %r，可选 %s", status, PROJECT_STATUS_CHOICES
        )
        return False

    sql: str = (
        "INSERT INTO projects (title, description, teacher, deadline, capacity, status) "
        "VALUES (?, ?, ?, ?, ?, ?)"
    )
    try:
        conn.execute(
            sql,
            (
                normalize_text(project.title),
                normalize_text(project.description),
                normalize_text(project.teacher),
                normalize_text(project.deadline),
                int(project.capacity),
                status,
            ),
        )
        conn.commit()
        return True
    except sqlite3.IntegrityError as exc:
        # 例如 CHECK 约束（capacity < 0）
        conn.rollback()
        logger.warning("新增项目失败：约束冲突（%s）", exc)
        return False
    except sqlite3.Error as exc:
        conn.rollback()
        logger.error("新增项目失败：数据库错误 %s", exc)
        return False


# ----------------------------------------------------------------------
# 项目：改 / 删
# ----------------------------------------------------------------------
def update_project(conn: sqlite3.Connection, project: Project) -> bool:
    """按项目编号修改项目信息。

    名额不得改到比当前已选人数还小，否则会与业务规则冲突。

    :param conn: 数据库连接
    :param project: 携带最新信息的项目实体
    :return: 修改成功返回 ``True``；项目不存在、名额非法或名额小于已选人数返回 ``False``
    """
    if project.project_id <= 0:
        logger.warning("修改项目失败：项目编号非法 -> %r", project.project_id)
        return False
    if not is_valid_name(project.title) or not is_valid_name(project.teacher):
        logger.warning("修改项目失败：项目名称或指导教师为空")
        return False
    if not is_valid_capacity(project.capacity):
        logger.warning("修改项目失败：名额非法 -> %r", project.capacity)
        return False
    if not is_valid_date(project.deadline):
        logger.warning("修改项目失败：截止日期格式非法 -> %r", project.deadline)
        return False
    status: str = normalize_text(project.status) or "进行中"
    if not is_valid_project_status(status):
        logger.warning(
            "修改项目失败：状态非法 -> %r，可选 %s", status, PROJECT_STATUS_CHOICES
        )
        return False

    # 名额收紧时不能低于已选题人数
    if project.capacity > 0:
        current: int = count_members(conn, project.project_id)
        if current > project.capacity:
            logger.warning(
                "修改项目失败：已有 %d 人选题，名额不能改为 %d",
                current,
                project.capacity,
            )
            return False

    sql: str = (
        "UPDATE projects SET title = ?, description = ?, teacher = ?, "
        "deadline = ?, capacity = ?, status = ? WHERE project_id = ?"
    )
    try:
        cursor: sqlite3.Cursor = conn.execute(
            sql,
            (
                normalize_text(project.title),
                normalize_text(project.description),
                normalize_text(project.teacher),
                normalize_text(project.deadline),
                int(project.capacity),
                status,
                project.project_id,
            ),
        )
        conn.commit()
        if cursor.rowcount == 0:
            logger.warning("修改项目失败：编号 %s 不存在", project.project_id)
            return False
        return True
    except sqlite3.IntegrityError as exc:
        conn.rollback()
        logger.warning("修改项目失败：约束冲突（%s）", exc)
        return False
    except sqlite3.Error as exc:
        conn.rollback()
        logger.error("修改项目失败：数据库错误 %s", exc)
        return False


def delete_project(conn: sqlite3.Connection, project_id: int) -> bool:
    """按编号删除项目。

    选题记录（enrollments）、任务、成绩因外键级联删除而一并清理。

    :param conn: 数据库连接
    :param project_id: 项目编号
    :return: 删除成功返回 ``True``，项目不存在返回 ``False``
    """
    try:
        cursor: sqlite3.Cursor = conn.execute(
            "DELETE FROM projects WHERE project_id = ?", (project_id,)
        )
        conn.commit()
        if cursor.rowcount == 0:
            logger.warning("删除项目失败：编号 %s 不存在", project_id)
            return False
        return True
    except sqlite3.IntegrityError as exc:
        conn.rollback()
        logger.warning("删除项目失败：存在关联数据（%s）", exc)
        return False
    except sqlite3.Error as exc:
        conn.rollback()
        logger.error("删除项目失败：数据库错误 %s", exc)
        return False


# ----------------------------------------------------------------------
# 项目：查
# ----------------------------------------------------------------------
def get_project(conn: sqlite3.Connection, project_id: int) -> Project | None:
    """按编号查询单个项目。

    :param conn: 数据库连接
    :param project_id: 项目编号
    :return: 项目实体；不存在或查询出错时返回 ``None``
    """
    sql: str = f"SELECT {_PROJECT_COLUMNS} FROM projects WHERE project_id = ?"
    try:
        row: sqlite3.Row | None = conn.execute(sql, (project_id,)).fetchone()
    except sqlite3.Error as exc:
        logger.error("查询项目失败：数据库错误 %s", exc)
        return None
    return Project.from_row(row) if row is not None else None


def search_projects(
    conn: sqlite3.Connection,
    title: str = "",
    teacher: str = "",
) -> list[Project]:
    """按项目名称、指导教师筛选项目，两个条件都是模糊匹配且可任意组合。

    :param conn: 数据库连接
    :param title: 项目名称关键词，空串表示不限制
    :param teacher: 指导教师关键词，空串表示不限制
    :return: 命中的项目列表；查询出错时返回空列表
    """
    conditions: list[str] = []
    params: list[str] = []

    # 动态拼接条件，但值始终走占位符，SQL 文本里不出现用户输入
    if normalize_text(title):
        conditions.append("title LIKE ?")
        params.append(f"%{normalize_text(title)}%")
    if normalize_text(teacher):
        conditions.append("teacher LIKE ?")
        params.append(f"%{normalize_text(teacher)}%")

    where_clause: str = f" WHERE {' AND '.join(conditions)}" if conditions else ""
    sql: str = (
        f"SELECT {_PROJECT_COLUMNS} FROM projects{where_clause} "
        "ORDER BY project_id"
    )
    try:
        rows: list[sqlite3.Row] = conn.execute(sql, tuple(params)).fetchall()
    except sqlite3.Error as exc:
        logger.error("筛选项目失败：数据库错误 %s", exc)
        return []
    return [Project.from_row(row) for row in rows]


# ----------------------------------------------------------------------
# 选题（学生加入项目）
# ----------------------------------------------------------------------
def count_members(conn: sqlite3.Connection, project_id: int) -> int:
    """统计某个项目已选题的人数。

    :param conn: 数据库连接
    :param project_id: 项目编号
    :return: 人数；查询出错时返回 ``0``
    """
    sql: str = "SELECT COUNT(*) AS total FROM enrollments WHERE project_id = ?"
    try:
        row: sqlite3.Row | None = conn.execute(sql, (project_id,)).fetchone()
    except sqlite3.Error as exc:
        logger.error("统计项目人数失败：数据库错误 %s", exc)
        return 0
    return int(row["total"]) if row is not None else 0


def is_project_full(conn: sqlite3.Connection, project_id: int) -> bool:
    """判断项目名额是否已满（``capacity <= 0`` 视为不限，永远不满）。

    :param conn: 数据库连接
    :param project_id: 项目编号
    :return: 已满返回 ``True``；项目不存在或名额不限返回 ``False``
    """
    project: Project | None = get_project(conn, project_id)
    if project is None:
        return False
    if project.is_unlimited:
        return False
    return count_members(conn, project_id) >= project.capacity


def join_project(
    conn: sqlite3.Connection,
    project_id: int,
    student_id: str,
    role: str = ROLE_MEMBER,
) -> bool:
    """学生选题：把学生加入项目。

    依次校验：学号与角色合法 -> 项目存在 -> 学生存在 -> 未重复选题 -> 名额未满。
    """
    if not is_valid_student_id(student_id):
        logger.warning("选题失败：学号非法 -> %r", student_id)
        return False
    if not is_valid_role(role):
        logger.warning("选题失败：角色非法 -> %r，可选 %s", role, ROLE_CHOICES)
        return False

    project: Project | None = get_project(conn, project_id)
    if project is None:
        logger.warning("选题失败：项目 %s 不存在", project_id)
        return False

    # 学生是否存在
    try:
        exists: sqlite3.Row | None = conn.execute(
            "SELECT 1 FROM students WHERE student_id = ?",
            (normalize_text(student_id),),
        ).fetchone()
    except sqlite3.Error as exc:
        logger.error("选题失败：数据库错误 %s", exc)
        return False
    if exists is None:
        logger.warning("选题失败：学号 %s 不存在", student_id)
        return False

    # 【提前】检查是否重复选题，优先于名额判断
    try:
        dup: sqlite3.Row | None = conn.execute(
            "SELECT 1 FROM enrollments WHERE project_id = ? AND student_id = ?",
            (project_id, normalize_text(student_id)),
        ).fetchone()
    except sqlite3.Error as exc:
        logger.error("选题失败：数据库错误 %s", exc)
        return False
    if dup is not None:
        logger.warning("选题失败：学号 %s 已选过项目 %s", student_id, project_id)
        return False

    # 名额校验：capacity 为 0 表示不限
    if not project.is_unlimited:
        current: int = count_members(conn, project_id)
        if current >= project.capacity:
            logger.warning(
                "选题失败：项目 %s 名额已满（%d/%d）",
                project_id,
                current,
                project.capacity,
            )
            return False

    sql: str = (
        "INSERT INTO enrollments (student_id, project_id, role) VALUES (?, ?, ?)"
    )
    try:
        conn.execute(sql, (normalize_text(student_id), project_id, normalize_text(role)))
        conn.commit()
        return True
    except sqlite3.IntegrityError as exc:
        conn.rollback()
        logger.warning(
            "选题失败：学号 %s 已选过项目 %s（%s）", student_id, project_id, exc
        )
        return False
    except sqlite3.Error as exc:
        conn.rollback()
        logger.error("选题失败：数据库错误 %s", exc)
        return False


def update_member_role(
    conn: sqlite3.Connection,
    project_id: int,
    student_id: str,
    role: str,
) -> bool:
    """修改学生在项目中的组内角色。

    :param conn: 数据库连接
    :param project_id: 项目编号
    :param student_id: 学号
    :param role: 新角色，只能是 ``组长`` 或 ``组员``
    :return: 修改成功返回 ``True``；角色非法或该生未选此项目返回 ``False``
    """
    if not is_valid_role(role):
        logger.warning("修改角色失败：角色非法 -> %r", role)
        return False
    if not is_valid_student_id(student_id):
        logger.warning("修改角色失败：学号非法 -> %r", student_id)
        return False

    sql: str = "UPDATE enrollments SET role = ? WHERE project_id = ? AND student_id = ?"
    try:
        cursor: sqlite3.Cursor = conn.execute(
            sql, (normalize_text(role), project_id, normalize_text(student_id))
        )
        conn.commit()
        if cursor.rowcount == 0:
            logger.warning(
                "修改角色失败：学号 %s 未选项目 %s", student_id, project_id
            )
            return False
        return True
    except sqlite3.IntegrityError as exc:
        conn.rollback()
        logger.warning("修改角色失败：约束冲突（%s）", exc)
        return False
    except sqlite3.Error as exc:
        conn.rollback()
        logger.error("修改角色失败：数据库错误 %s", exc)
        return False


def list_project_members(
    conn: sqlite3.Connection,
    project_id: int,
) -> list[tuple[Student, str]]:
    """查询项目的全部成员及其组内角色。

    :param conn: 数据库连接
    :param project_id: 项目编号
    :return: ``(学生实体, 角色)`` 列表，按加入时间排序；查询出错时返回空列表
    """
    sql: str = (
        "SELECT s.student_id, s.name, s.class_name, s.email, s.phone, e.role "
        "FROM enrollments AS e "
        "JOIN students AS s ON s.student_id = e.student_id "
        "WHERE e.project_id = ? ORDER BY e.enroll_time, s.student_id"
    )
    try:
        rows: list[sqlite3.Row] = conn.execute(sql, (project_id,)).fetchall()
    except sqlite3.Error as exc:
        logger.error("查询项目成员失败：数据库错误 %s", exc)
        return []
    return [(Student.from_row(row), str(row["role"])) for row in rows]


# ----------------------------------------------------------------------
# 项目状态流转
# ----------------------------------------------------------------------
def set_project_status(conn: sqlite3.Connection, project_id: int, status: str) -> bool:
    """单独修改项目状态（未开始 / 进行中 / 已结束）。

    :param conn: 数据库连接
    :param project_id: 项目编号
    :param status: 新的项目状态
    :return: 修改成功返回 ``True``；状态非法或项目不存在返回 ``False``
    """
    if not is_valid_project_status(status):
        logger.warning(
            "修改项目状态失败：状态非法 -> %r，可选 %s", status, PROJECT_STATUS_CHOICES
        )
        return False
    try:
        cursor: sqlite3.Cursor = conn.execute(
            "UPDATE projects SET status = ? WHERE project_id = ?",
            (normalize_text(status), project_id),
        )
        conn.commit()
        if cursor.rowcount == 0:
            logger.warning("修改项目状态失败：编号 %s 不存在", project_id)
            return False
        return True
    except sqlite3.Error as exc:
        conn.rollback()
        logger.error("修改项目状态失败：数据库错误 %s", exc)
        return False


def count_projects_by_status(conn: sqlite3.Connection) -> list[tuple[str, int]]:
    """统计各状态下的项目数量，供概览展示（含数量为 0 的状态）。

    :param conn: 数据库连接
    :return: ``(状态, 数量)`` 列表，按预定义状态顺序排列
    """
    result: dict[str, int] = {status: 0 for status in PROJECT_STATUS_CHOICES}
    try:
        rows: list[sqlite3.Row] = conn.execute(
            "SELECT status, COUNT(*) AS total FROM projects GROUP BY status"
        ).fetchall()
    except sqlite3.Error as exc:
        logger.error("统计项目状态失败：数据库错误 %s", exc)
        return [(status, 0) for status in PROJECT_STATUS_CHOICES]
    for row in rows:
        key: str = str(row["status"])
        if key in result:
            result[key] = int(row["total"])
    return [(status, result[status]) for status in PROJECT_STATUS_CHOICES]
