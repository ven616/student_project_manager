import os
import sqlite3
import sys
import unittest
from datetime import date

# 将项目根目录加入 sys.path，确保直接运行测试文件时能正确导入 models/services
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from models.grade import Grade
from models.project import Project
from models.student import Student
from models.task import Task
from services import (
    grade_service,
    project_service,
    stats_service,
    student_service,
    task_service,
)

SCHEMA_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "database",
    "schema.sql",
)


class TestServices(unittest.TestCase):
    """业务层单元测试：使用内存数据库(':memory:')，不操作磁盘文件。"""

    def setUp(self) -> None:
        """每个用例前：创建内存数据库并执行 schema.sql 建表。"""
        self.conn: sqlite3.Connection = sqlite3.connect(":memory:")
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON;")
        with open(SCHEMA_PATH, "r", encoding="utf-8") as f:
            self.conn.executescript(f.read())
        self.conn.commit()

    def tearDown(self) -> None:
        """每个用例后：自动关闭连接。"""
        self.conn.close()

    # ------------------------------------------------------------------
    # 用例 1：新增学生
    # ------------------------------------------------------------------
    def test_add_student(self) -> None:
        """测试目的：验证新增学生返回 True，且能按学号查到该学生；重复学号应失败。"""
        student = Student(
            student_id="23001",
            name="张三",
            class_name="三班",
            email="zhangsan@example.com",
            phone="13800000001",
        )
        ok = student_service.add_student(self.conn, student)
        self.assertTrue(ok, "新增学生应返回 True")

        found = student_service.get_student_by_id(self.conn, "23001")
        self.assertIsNotNone(found, "新增后应能按学号查询到学生")
        self.assertEqual(found.name, "张三")
        self.assertEqual(found.class_name, "三班")

        # 重复学号（主键冲突）应返回 False
        duplicate = student_service.add_student(self.conn, student)
        self.assertFalse(duplicate, "重复学号应返回 False")

    # ------------------------------------------------------------------
    # 用例 2：项目选题名额满时不能加入
    # ------------------------------------------------------------------
    def test_join_project_when_full(self) -> None:
        """测试目的：验证项目名额满后，后续学生选题返回 False；重复选题也返回 False。"""
        # 准备一个容量为 1 的项目
        self.conn.execute(
            "INSERT INTO projects (project_id, title, description, teacher, deadline, capacity) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (1, "测试项目", "描述", "王老师", "2026-12-31", 1),
        )
        # 准备两名学生
        self.conn.executemany(
            "INSERT INTO students (student_id, name, class_name, email, phone) "
            "VALUES (?, ?, ?, ?, ?)",
            [
                ("23001", "学生甲", "一班", "a@test.com", "13900000001"),
                ("23002", "学生乙", "一班", "b@test.com", "13900000002"),
            ],
        )
        self.conn.commit()

        # 第 1 名学生加入成功
        ok1 = project_service.join_project(self.conn, 1, "23001")
        self.assertTrue(ok1, "名额未满时第一个学生加入应成功")

        # 第 2 名学生加入失败（名额已满）
        ok2 = project_service.join_project(self.conn, 1, "23002")
        self.assertFalse(ok2, "项目名额已满时加入应返回 False")

        # 第 1 名学生重复加入失败（唯一约束）
        ok3 = project_service.join_project(self.conn, 1, "23001")
        self.assertFalse(ok3, "同一学生重复选同一项目应返回 False")

    # ------------------------------------------------------------------
    # 用例 3：统计项目参与人数
    # ------------------------------------------------------------------
    def test_count_students_per_project(self) -> None:
        """测试目的：验证 count_students_per_project 返回的人数统计正确。"""
        # 准备两个项目：P1 容量 2，P2 容量 1
        self.conn.executemany(
            "INSERT INTO projects (project_id, title, description, teacher, deadline, capacity) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            [
                (1, "项目一", "d1", "王老师", "2026-12-31", 2),
                (2, "项目二", "d2", "李老师", "2026-12-31", 1),
            ],
        )
        # 准备三名学生
        self.conn.executemany(
            "INSERT INTO students (student_id, name, class_name, email, phone) "
            "VALUES (?, ?, ?, ?, ?)",
            [
                ("23001", "甲", "一班", "a@test.com", "13900000001"),
                ("23002", "乙", "一班", "b@test.com", "13900000002"),
                ("23003", "丙", "二班", "c@test.com", "13900000003"),
            ],
        )
        self.conn.commit()

        # P1 加入 2 人；P2 无人加入
        self.assertTrue(project_service.join_project(self.conn, 1, "23001"))
        self.assertTrue(project_service.join_project(self.conn, 1, "23002"))

        stats = stats_service.count_students_per_project(self.conn)
        by_id = {s.project_id: s for s in stats}

        self.assertIn(1, by_id, "统计结果应包含项目一")
        self.assertIn(2, by_id, "统计结果应包含项目二")

        self.assertEqual(by_id[1].member_count, 2, "项目一应有 2 人参与")
        self.assertEqual(by_id[1].title, "项目一")
        self.assertEqual(by_id[1].capacity, 2)

        self.assertEqual(by_id[2].member_count, 0, "无人选题的项目人数应为 0")
        self.assertEqual(by_id[2].title, "项目二")


class TestGradeAndStatus(unittest.TestCase):
    """成绩、项目状态与任务进度的业务层单元测试。"""

    def setUp(self) -> None:
        self.conn: sqlite3.Connection = sqlite3.connect(":memory:")
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON;")
        with open(SCHEMA_PATH, "r", encoding="utf-8") as f:
            self.conn.executescript(f.read())
        self.conn.commit()
        # 准备公共数据：2 名学生、1 个项目，2 人均已选题
        self.conn.executemany(
            "INSERT INTO students (student_id, name, class_name, email, phone) "
            "VALUES (?, ?, ?, ?, ?)",
            [
                ("S001", "甲", "一班", "", ""),
                ("S002", "乙", "二班", "", ""),
            ],
        )
        self.conn.execute(
            "INSERT INTO projects (project_id, title, description, teacher, deadline, capacity, status) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (1, "项目一", "描述", "王老师", "2026-12-31", 2, "未开始"),
        )
        self.conn.executemany(
            "INSERT INTO enrollments (student_id, project_id, role) VALUES (?, ?, ?)",
            [("S001", 1, "组长"), ("S002", 1, "组员")],
        )
        self.conn.commit()

    def tearDown(self) -> None:
        self.conn.close()

    # ------------------------------------------------------------------
    # 用例 4：成绩录入校验与排名统计
    # ------------------------------------------------------------------
    def test_grade_validation_and_ranking(self) -> None:
        """验证分数越界被拒绝；合法成绩可录入，并被正确排名与统计。"""
        # 越界分数应被拒绝
        self.assertFalse(
            grade_service.add_grade(self.conn, Grade(1, "S001", 120.0, "")),
            "超过 100 的分数应录入失败",
        )
        # 未选题的学生不应能录入成绩
        self.assertFalse(
            grade_service.add_grade(self.conn, Grade(1, "S999", 90.0, "")),
            "未选题学生应录入失败",
        )

        # 合法成绩：按分数降序排名（竞赛排名法，同分并列）
        self.assertTrue(grade_service.add_grade(self.conn, Grade(1, "S001", 90.0, "优秀")))
        self.assertTrue(grade_service.add_grade(self.conn, Grade(1, "S002", 80.0, "良好")))
        self.assertFalse(
            grade_service.add_grade(self.conn, Grade(1, "S001", 95.0, "重复")),
            "同一学生同一项目重复录入应失败",
        )

        ranking = stats_service.grade_ranking(self.conn)
        self.assertEqual([r.rank for r in ranking], [1, 2])
        self.assertEqual(ranking[0].student_id, "S001")
        self.assertEqual(ranking[0].score, 90.0)

        dist = stats_service.score_distribution(self.conn)
        self.assertEqual(dist.count, 2)
        self.assertEqual(dist.max_score, 90.0)
        self.assertEqual(dist.min_score, 80.0)
        self.assertEqual(dist.avg_score, 85.0)
        self.assertEqual(dist.buckets["90-100"], 1)   # 90 分
        self.assertEqual(dist.buckets["80-89"], 1)    # 80 分

    # ------------------------------------------------------------------
    # 用例 5：项目状态与任务状态流转
    # ------------------------------------------------------------------
    def test_project_and_task_status(self) -> None:
        """验证项目状态可修改、任务状态按规则流转，非法状态被拒绝。"""
        self.assertEqual(project_service.get_project(self.conn, 1).status, "未开始")

        self.assertTrue(project_service.set_project_status(self.conn, 1, "进行中"))
        self.assertEqual(project_service.get_project(self.conn, 1).status, "进行中")
        self.assertFalse(project_service.set_project_status(self.conn, 1, "非法状态"))
        self.assertEqual(
            dict(project_service.count_projects_by_status(self.conn))["进行中"], 1
        )

        # 新增任务后按规则流转：未开始 -> 进行中 -> 已完成 -> 进行中（重开）
        self.assertTrue(
            task_service.add_task(self.conn, Task(0, 1, "任务A", deadline="2020-01-01"))
        )
        task = task_service.list_tasks(self.conn)[0]
        self.assertEqual(task.status, "未开始")
        self.assertTrue(task_service.set_task_status(self.conn, task.task_id, "进行中"))
        self.assertTrue(task_service.set_task_status(self.conn, task.task_id, "已完成"))
        self.assertTrue(task_service.set_task_status(self.conn, task.task_id, "进行中"))
        # 不允许一步跳到非法状态
        self.assertFalse(task_service.set_task_status(self.conn, task.task_id, "未知"))

    # ------------------------------------------------------------------
    # 用例 6：逾期任务识别
    # ------------------------------------------------------------------
    def test_overdue_tasks(self) -> None:
        """验证逾期任务识别：未完成且过期算逾期，已完成或未来截止不算。"""
        ref = date(2026, 12, 16)
        self.assertTrue(
            task_service.add_task(
                self.conn, Task(0, 1, "已逾期", deadline="2026-12-01")
            )
        )
        self.assertTrue(
            task_service.add_task(
                self.conn, Task(0, 1, "未逾期", deadline="2026-12-31")
            )
        )
        self.assertTrue(
            task_service.add_task(
                self.conn, Task(0, 1, "已完成但过期", deadline="2026-12-01", status="已完成")
            )
        )
        overdue = task_service.list_overdue_tasks(self.conn, today=ref)
        titles = [t.title for t in overdue]
        self.assertIn("已逾期", titles)
        self.assertNotIn("未逾期", titles)
        self.assertNotIn("已完成但过期", titles)


if __name__ == "__main__":
    unittest.main(verbosity=2)