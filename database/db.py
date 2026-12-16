"""数据库访问层。

职责：
1. 提供统一的数据库连接入口 ``get_conn()``（开启外键约束、行工厂）；
2. 提供 ``init_db()`` 读取 ``schema.sql`` 并建表；
3. 提供三个参数化查询工具函数，供上层业务复用。

约定：
- 统一使用 ``sqlite3`` 标准库，不使用任何 ORM；
- 所有 SQL 中的数据值一律通过占位符 ``?`` 传入，禁止字符串拼接；
- 所有 sqlite 异常统一捕获并转换为带上下文信息的 ``DatabaseError``。
"""

from __future__ import annotations

import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Any, Iterable, Sequence

from config import DB_PATH

# schema.sql 与本文件位于同一目录
SCHEMA_FILE: Path = Path(__file__).resolve().with_name("schema.sql")

# 期望的表结构快照：表名 -> 必须存在的列。
# 用于在启动时发现"旧版本数据库"（表已存在但字段对不上），给出明确提示，
# 否则 CREATE TABLE IF NOT EXISTS 会跳过旧表，随后建索引时报 no such column。
EXPECTED_SCHEMA: dict[str, tuple[str, ...]] = {
    "students": ("student_id", "name", "class_name", "email", "phone", "created_at"),
    "projects": (
        "project_id",
        "title",
        "description",
        "teacher",
        "deadline",
        "capacity",
        "status",
        "created_at",
    ),
    "enrollments": ("enrollment_id", "student_id", "project_id", "role", "enroll_time"),
    "tasks": (
        "task_id",
        "project_id",
        "title",
        "description",
        "assignee_id",
        "deadline",
        "status",
        "created_at",
    ),
    "grades": ("grade_id", "project_id", "student_id", "score", "comment", "graded_at"),
}


class DatabaseError(RuntimeError):
    """数据库操作异常的统一包装类型。

    对外抛出该异常，避免上层代码直接依赖 ``sqlite3.Error`` 的细节。
    """


# ----------------------------------------------------------------------
# 连接管理
# ----------------------------------------------------------------------
def get_conn(db_path: str | Path = DB_PATH) -> sqlite3.Connection:
    """创建并返回一个数据库连接。

    连接默认开启：外键约束（SQLite 默认关闭，必须显式打开）、
    ``Row`` 行工厂（支持按列名取值），以及 ``timeout`` 等待锁时间。

    :param db_path: 数据库文件路径，默认为 ``config.DB_PATH``
    :return: 已配置好的 ``sqlite3.Connection`` 对象
    :raises DatabaseError: 连接建立失败时抛出
    """
    try:
        conn = sqlite3.connect(str(db_path), timeout=10)
        conn.row_factory = sqlite3.Row          # 查询结果可按列名访问
        conn.execute("PRAGMA foreign_keys = ON")  # SQLite 需手动开启外键约束
        return conn
    except sqlite3.Error as exc:                # pragma: no cover - 环境异常
        raise DatabaseError(f"打开数据库失败：{db_path}（{exc}）") from exc


def _table_columns(conn: sqlite3.Connection, table: str) -> tuple[str, ...]:
    """读取一张表实际的列名。

    :param conn: 数据库连接
    :param table: 表名（仅来自模块内常量，不接受外部输入）
    :return: 列名元组；表不存在时返回空元组
    """
    rows: list[sqlite3.Row] = conn.execute(f"PRAGMA table_info({table})").fetchall()
    return tuple(str(row["name"]) for row in rows)


def check_schema(conn: sqlite3.Connection) -> list[str]:
    """检查现有数据库的表结构是否与当前代码匹配。

    只检查"表已存在但列不匹配"的情况；表不存在属于首次运行，交由建表脚本创建。

    :param conn: 数据库连接
    :return: 问题描述列表，结构一致时返回空列表
    """
    problems: list[str] = []
    for table, expected in EXPECTED_SCHEMA.items():
        actual: tuple[str, ...] = _table_columns(conn, table)
        if not actual:
            continue                       # 表还不存在，init_db 会创建
        missing: list[str] = [col for col in expected if col not in actual]
        if missing:
            problems.append(f"{table} 表缺少字段 {missing}")
    return problems


def init_db(db_path: str | Path = DB_PATH) -> None:
    """初始化数据库：执行 ``schema.sql`` 创建全部数据表与索引。

    执行前会先做一次结构校验：如果磁盘上已经存在**旧版本**的库（表在、字段对不上），
    直接报错提示删除库文件，而不是让后面的建索引语句抛出难以理解的
    ``no such column``。

    脚本中使用了 ``CREATE TABLE IF NOT EXISTS``，因此重复调用是安全的，
    不会清空已有数据。

    :param db_path: 数据库文件路径，默认为 ``config.DB_PATH``
    :raises DatabaseError: 脚本读取失败、结构过期或建表语句执行失败时抛出
    """
    try:
        sql_script: str = SCHEMA_FILE.read_text(encoding="utf-8")
    except OSError as exc:
        raise DatabaseError(f"读取建表脚本失败：{SCHEMA_FILE}（{exc}）") from exc

    try:
        # closing 保证连接在结束时一定关闭，with 语句负责提交
        with closing(get_conn(db_path)) as conn, conn:
            problems: list[str] = check_schema(conn)
            if problems:
                raise DatabaseError(
                    "数据库结构已过期（"
                    + "；".join(problems)
                    + f"）。请删除 {db_path} 后重新运行程序。"
                )
            conn.executescript(sql_script)
    except sqlite3.Error as exc:
        raise DatabaseError(f"初始化数据库失败：{exc}") from exc


# ----------------------------------------------------------------------
# 参数化查询工具（供后续阶段的数据访问复用）
# ----------------------------------------------------------------------
def execute(
    sql: str,
    params: Sequence[Any] | Iterable[Any] = (),
    db_path: str | Path = DB_PATH,
) -> int:
    """执行写操作（INSERT / UPDATE / DELETE）并提交事务。

    :param sql: 带占位符的 SQL 语句，例如 ``"UPDATE ... WHERE id = ?"``
    :param params: 与占位符一一对应的参数序列
    :param db_path: 数据库文件路径
    :return: 受影响的行数
    :raises DatabaseError: SQL 执行失败时抛出
    """
    try:
        with closing(get_conn(db_path)) as conn, conn:
            cursor = conn.execute(sql, tuple(params))
            return cursor.rowcount
    except sqlite3.Error as exc:
        raise DatabaseError(f"写操作失败：{exc}；SQL={sql}") from exc


def fetch_one(
    sql: str,
    params: Sequence[Any] | Iterable[Any] = (),
    db_path: str | Path = DB_PATH,
) -> sqlite3.Row | None:
    """执行查询并返回第一行结果。

    :param sql: 带占位符的查询语句
    :param params: 与占位符一一对应的参数序列
    :param db_path: 数据库文件路径
    :return: 命中的 ``sqlite3.Row``，无结果时返回 ``None``
    :raises DatabaseError: SQL 执行失败时抛出
    """
    try:
        with closing(get_conn(db_path)) as conn:
            return conn.execute(sql, tuple(params)).fetchone()
    except sqlite3.Error as exc:
        raise DatabaseError(f"查询失败：{exc}；SQL={sql}") from exc


def fetch_all(
    sql: str,
    params: Sequence[Any] | Iterable[Any] = (),
    db_path: str | Path = DB_PATH,
) -> list[sqlite3.Row]:
    """执行查询并返回全部结果行。

    :param sql: 带占位符的查询语句
    :param params: 与占位符一一对应的参数序列
    :param db_path: 数据库文件路径
    :return: 结果行列表，无结果时返回空列表
    :raises DatabaseError: SQL 执行失败时抛出
    """
    try:
        with closing(get_conn(db_path)) as conn:
            return conn.execute(sql, tuple(params)).fetchall()
    except sqlite3.Error as exc:
        raise DatabaseError(f"查询失败：{exc}；SQL={sql}") from exc