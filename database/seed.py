"""示例数据初始化（幂等）。

用途：向数据库补充可用于演示与评阅的测试数据，满足"每张表不少于五条记录，
成绩表与任务表尤其要有数据"的提交要求。

设计要点：
- 全部使用 ``INSERT OR IGNORE`` + 显式主键，重复运行不会产生重复数据；
- 先补全学生与项目，再写选题，最后写成绩与任务，保证外键顺序正确；
- 成绩覆盖各分数段，任务包含已完成 / 进行中 / 未开始三种状态及两条逾期任务，
  使"成绩分布"与"逾期提示"功能可被直接复现。

运行方式：``python database/seed.py``（也可 ``from database.seed import seed_data``）。
"""

from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

# 允许以 ``python database/seed.py`` 直接运行：把项目根目录加入搜索路径
_ROOT: Path = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from config import DB_PATH
from database.db import init_db

# 学生：学号, 姓名, 班级, 邮箱, 电话
STUDENTS: tuple[tuple[str, str, str, str, str], ...] = (
    ("S001", "张三", "计科1班", "s001@example.com", "13800000001"),
    ("S002", "李四", "计科1班", "s002@example.com", "13800000002"),
    ("S003", "王五", "计科2班", "s003@example.com", "13800000003"),
    ("S004", "赵六", "计科2班", "s004@example.com", "13800000004"),
    ("S005", "孙七", "计科1班", "s005@example.com", "13800000005"),
    ("S006", "周八", "计科2班", "s006@example.com", "13800000006"),
)

# 项目：编号, 名称, 简介, 指导教师, 截止日期, 名额, 状态
PROJECTS: tuple[tuple[int, str, str, str, str, int, str], ...] = (
    (2, "项目二", "面向课程的示例项目", "李老师", "2026-12-31", 2, "进行中"),
    (3, "项目三", "学生信息管理 web 化", "李老师", "2026-12-31", 0, "进行中"),
    (4, "智能问答系统", "基于规则的问答原型", "王老师", "2026-12-20", 3, "进行中"),
    (5, "数据分析平台", "成绩数据可视化", "张老师", "2027-01-10", 3, "未开始"),
    (6, "校园天气预报", " weather 数据采集展示", "李老师", "2026-12-15", 2, "已结束"),
)

# 选题：学号, 项目编号, 组内角色
ENROLLMENTS: tuple[tuple[str, int, str], ...] = (
    ("S001", 2, "组长"),
    ("S002", 2, "组员"),
    ("S001", 3, "组员"),
    ("S003", 3, "组长"),
    ("S004", 3, "组员"),
    ("S004", 4, "组长"),
    ("S005", 4, "组员"),
    ("S006", 4, "组员"),
    ("S005", 5, "组长"),
    ("S006", 5, "组员"),
    ("S001", 6, "组长"),
    ("S002", 6, "组员"),
)

# 成绩：项目编号, 学号, 分数, 评语（覆盖 90/80/70/60/不及格 各分数段）
GRADES: tuple[tuple[int, str, float, str], ...] = (
    (2, "S001", 95.0, "需求清晰，实现完整"),
    (2, "S002", 88.0, "完成情况良好"),
    (3, "S001", 76.0, "功能基本实现"),
    (3, "S003", 65.0, "需加强测试"),
    (3, "S004", 58.0, "进度滞后，需补做"),
    (4, "S005", 82.0, "界面较规范"),
    (4, "S006", 92.0, "有创新设计"),
    (6, "S002", 71.0, "按期完成"),
    (6, "S001", 83.0, "文档完整"),
)

# 任务：编号, 项目编号, 标题, 详情, 负责人学号, 截止日期, 状态
# 截止日期早于 2026-12-16 且未完成的两条用于演示"逾期提示"
TASKS: tuple[tuple[int, int, str, str, str, str, str], ...] = (
    (1, 2, "需求调研", "完成需求说明书", "S001", "2026-11-01", "已完成"),
    (2, 2, "界面设计", "绘制主要界面原型", "S002", "2026-12-01", "进行中"),
    (3, 3, "数据清洗", "整理测试数据", "S003", "2026-12-10", "未开始"),
    (4, 4, "模型训练", "训练问答匹配模型", "S005", "2026-12-20", "进行中"),
    (5, 4, "文档撰写", "编写使用说明", "S006", "2026-12-25", "未开始"),
    (6, 6, "系统测试", "功能回归测试", "S001", "2026-12-15", "已完成"),
    (7, 5, "环境搭建", "配置开发环境", "", "", "未开始"),
)


def seed_data(db_path: str | Path = DB_PATH) -> dict[str, int]:
    """向数据库写入示例数据（幂等，可重复调用）。

    :param db_path: 数据库文件路径
    :return: 各表的期望记录数字典，便于调用方核对
    """
    init_db(db_path)
    conn: sqlite3.Connection = sqlite3.connect(str(db_path))
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        with conn:
            conn.executemany(
                "INSERT OR IGNORE INTO students "
                "(student_id, name, class_name, email, phone) VALUES (?, ?, ?, ?, ?)",
                STUDENTS,
            )
            conn.executemany(
                "INSERT OR IGNORE INTO projects "
                "(project_id, title, description, teacher, deadline, capacity, status) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                PROJECTS,
            )
            conn.executemany(
                "INSERT OR IGNORE INTO enrollments "
                "(student_id, project_id, role) VALUES (?, ?, ?)",
                ENROLLMENTS,
            )
            conn.executemany(
                "INSERT OR IGNORE INTO grades "
                "(project_id, student_id, score, comment) VALUES (?, ?, ?, ?)",
                GRADES,
            )
            # 负责人为空时写 NULL，避免空串触发外键约束
            task_rows = [
                (tid, pid, title, desc, owner or None, deadline, status)
                for tid, pid, title, desc, owner, deadline, status in TASKS
            ]
            conn.executemany(
                "INSERT OR IGNORE INTO tasks "
                "(task_id, project_id, title, description, assignee_id, deadline, status) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                task_rows,
            )
    finally:
        conn.close()

    return {
        "students": len(STUDENTS),
        "projects": len(PROJECTS),
        "enrollments": len(ENROLLMENTS),
        "grades": len(GRADES),
        "tasks": len(TASKS),
    }


if __name__ == "__main__":
    counts: dict[str, int] = seed_data()
    print("[完成] 示例数据写入成功（幂等，可重复运行）")
    for table, expected in counts.items():
        print(f"  {table}: 期望不少于 {expected} 条")
