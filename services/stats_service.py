"""统计业务逻辑：项目参与人数、班级人数与项目平均成绩。

约定与其它 service 一致：连接由调用方传入，SQL 全参数化，异常捕获后返回空列表。
查询结果用 ``NamedTuple`` 返回，界面层既能按字段取值，也能直接解包。
"""

from __future__ import annotations

import logging
import sqlite3
from typing import NamedTuple

logger = logging.getLogger(__name__)


class ProjectMemberStat(NamedTuple):
    """单个项目的参与人数统计结果。

    :ivar project_id: 项目编号
    :ivar title: 项目名称
    :ivar capacity: 名额上限，``0`` 表示不限
    :ivar member_count: 已参与学生人数
    """

    project_id: int
    title: str
    capacity: int
    member_count: int


class ClassStat(NamedTuple):
    """单个班级的汇总统计。

    :ivar class_name: 班级名称
    :ivar student_count: 班级学生人数
    :ivar avg_score: 该班学生在各项目中的平均成绩，无成绩时为 ``None``
    """

    class_name: str
    student_count: int
    avg_score: float | None


class GradeRank(NamedTuple):
    """成绩排名中的一行。

    :ivar rank: 名次（同分并列，采用竞赛排名 1/2/2/4）
    :ivar student_id: 学号
    :ivar name: 姓名
    :ivar project_id: 项目编号
    :ivar title: 项目名称
    :ivar score: 分数
    """

    rank: int
    student_id: str
    name: str
    project_id: int
    title: str
    score: float


class ScoreDistribution(NamedTuple):
    """分数分布统计结果。

    :ivar avg_score: 平均分；无成绩时为 ``None``
    :ivar max_score: 最高分；无成绩时为 ``None``
    :ivar min_score: 最低分；无成绩时为 ``None``
    :ivar count: 成绩条数
    :ivar buckets: 各分数段计数，键为 ``"0-59"`` 等区间文本
    """

    avg_score: float | None
    max_score: float | None
    min_score: float | None
    count: int
    buckets: dict[str, int]


# 分数段定义（下限含、上限不含；最后一段含 100）
SCORE_BUCKETS: tuple[tuple[str, float, float], ...] = (
    ("0-59", 0.0, 60.0),
    ("60-69", 60.0, 70.0),
    ("70-79", 70.0, 80.0),
    ("80-89", 80.0, 90.0),
    ("90-100", 90.0, 100.0),
)


def count_students_per_project(conn: sqlite3.Connection) -> list[ProjectMemberStat]:
    """统计每个项目的参与学生人数。

    以 ``projects`` 为主表左连接 ``enrollments``，因此还没有人选题的项目
    也会出现在结果里，人数为 0，方便界面展示"未开张"的项目。

    :param conn: 数据库连接
    :return: 按项目编号排序的统计列表；查询出错时返回空列表
    """
    sql: str = (
        "SELECT p.project_id, p.title, p.capacity, "
        "       COUNT(e.student_id) AS member_count "
        "FROM projects AS p "
        "LEFT JOIN enrollments AS e ON e.project_id = p.project_id "
        "GROUP BY p.project_id, p.title, p.capacity "
        "ORDER BY p.project_id"
    )
    try:
        rows: list[sqlite3.Row] = conn.execute(sql).fetchall()
    except sqlite3.Error as exc:
        logger.error("统计项目人数失败：数据库错误 %s", exc)
        return []

    return [
        ProjectMemberStat(
            project_id=int(row["project_id"]),
            title=str(row["title"]),
            capacity=int(row["capacity"]),
            member_count=int(row["member_count"]),
        )
        for row in rows
    ]


def class_statistics(conn: sqlite3.Connection) -> list[ClassStat]:
    """统计各班级的学生人数，以及该班学生的项目平均成绩。

    说明：
    - 学生人数用 ``COUNT(DISTINCT student_id)``，避免一个学生有多条成绩时被重复计数；
    - 平均成绩用 ``AVG(g.score)``，左连接保证"没有成绩的班级"仍然出现在结果里，
      此时平均成绩为 ``None``；
    - 班级为空串的学生统一归到空串分组，由界面层显示为"（未填班级）"。

    :param conn: 数据库连接
    :return: 按班级名称排序的统计列表；查询出错时返回空列表
    """
    sql: str = (
        "SELECT s.class_name, "
        "       COUNT(DISTINCT s.student_id) AS student_count, "
        "       AVG(g.score) AS avg_score "
        "FROM students AS s "
        "LEFT JOIN grades AS g ON g.student_id = s.student_id "
        "GROUP BY s.class_name "
        "ORDER BY s.class_name"
    )
    try:
        rows: list[sqlite3.Row] = conn.execute(sql).fetchall()
    except sqlite3.Error as exc:
        logger.error("统计班级信息失败：数据库错误 %s", exc)
        return []

    return [
        ClassStat(
            class_name=str(row["class_name"]),
            student_count=int(row["student_count"]),
            avg_score=None if row["avg_score"] is None else float(row["avg_score"]),
        )
        for row in rows
    ]


# ----------------------------------------------------------------------
# 成绩分析：排名 / 最高最低分 / 分数分布
# ----------------------------------------------------------------------
def grade_ranking(
    conn: sqlite3.Connection, project_id: int | None = None
) -> list[GradeRank]:
    """成绩排名，按分数降序；相同分数并列同名次（竞赛排名法 1/2/2/4）。

    排序在 SQL 中完成（ORDER BY score DESC），名次在 Python 中根据分数变化
    递增，属于典型的"聚合统计 + 条件判断"算法，便于讲解数据处理过程。

    :param conn: 数据库连接
    :param project_id: 限定项目；``None`` 表示跨全部项目排名
    :return: 排名列表；无成绩时返回空列表
    """
    sql: str = (
        "SELECT g.project_id, g.student_id, g.score, "
        "       s.name AS student_name, p.title AS project_title "
        "FROM grades AS g "
        "JOIN students AS s ON s.student_id = g.student_id "
        "JOIN projects AS p ON p.project_id = g.project_id "
    )
    params: tuple[object, ...] = ()
    if project_id is not None:
        sql += "WHERE g.project_id = ? "
        params = (project_id,)
    sql += "ORDER BY g.score DESC, g.student_id"

    try:
        rows: list[sqlite3.Row] = conn.execute(sql, params).fetchall()
    except sqlite3.Error as exc:
        logger.error("成绩排名查询失败：数据库错误 %s", exc)
        return []

    result: list[GradeRank] = []
    rank: int = 0
    previous_score: float | None = None
    for index, row in enumerate(rows, start=1):
        score: float = float(row["score"])
        if previous_score is None or score != previous_score:
            rank = index
            previous_score = score
        result.append(
            GradeRank(
                rank=rank,
                student_id=str(row["student_id"]),
                name=str(row["student_name"]),
                project_id=int(row["project_id"]),
                title=str(row["project_title"]),
                score=score,
            )
        )
    return result


def score_distribution(
    conn: sqlite3.Connection, project_id: int | None = None
) -> ScoreDistribution:
    """成绩分布统计：平均分、最高分、最低分及各分数段人数。

    :param conn: 数据库连接
    :param project_id: 限定项目；``None`` 表示统计全部成绩
    :return: 分布统计结果；无成绩时各统计值为 ``None``、计数为 0
    """
    sql: str = "SELECT score FROM grades"
    params: tuple[object, ...] = ()
    if project_id is not None:
        sql += " WHERE project_id = ?"
        params = (project_id,)
    try:
        rows: list[sqlite3.Row] = conn.execute(sql, params).fetchall()
    except sqlite3.Error as exc:
        logger.error("成绩分布查询失败：数据库错误 %s", exc)
        return ScoreDistribution(None, None, None, 0, _empty_buckets())

    scores: list[float] = [float(row["score"]) for row in rows]
    if not scores:
        return ScoreDistribution(None, None, None, 0, _empty_buckets())

    buckets: dict[str, int] = _empty_buckets()
    for score in scores:
        for label, lower, upper in SCORE_BUCKETS:
            if lower <= score < upper or (label == "90-100" and score == 100.0):
                buckets[label] += 1
                break

    return ScoreDistribution(
        avg_score=sum(scores) / len(scores),
        max_score=max(scores),
        min_score=min(scores),
        count=len(scores),
        buckets=buckets,
    )


def _empty_buckets() -> dict[str, int]:
    """生成各分数段的空计数字典。"""
    return {label: 0 for label, _, _ in SCORE_BUCKETS}