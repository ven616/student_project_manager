"""图形界面冒烟测试。

依赖 tkinter 与可用的图形显示环境；任一条件不满足时自动跳过，
保证在无 Tk 的 Python 或纯命令行环境中不会影响其它测试。
"""

from __future__ import annotations

import os
import sqlite3
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

try:
    import tkinter as tk

    TK_AVAILABLE = True
except Exception:  # pragma: no cover - 取决于运行环境
    tk = None  # type: ignore[assignment]
    TK_AVAILABLE = False

SCHEMA_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "database",
    "schema.sql",
)


@unittest.skipUnless(TK_AVAILABLE, "当前 Python 未安装 tkinter，跳过图形界面测试")
class TestGuiSmoke(unittest.TestCase):
    """图形界面冒烟测试：使用内存数据库构建主窗口并切换全部功能页。"""

    app = None

    def setUp(self) -> None:
        """每个用例前：建立内存数据库、写入最小示例数据并创建主窗口。"""
        self.conn: sqlite3.Connection = sqlite3.connect(":memory:")
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON;")
        with open(SCHEMA_PATH, "r", encoding="utf-8") as f:
            self.conn.executescript(f.read())
        self.conn.commit()

        from models import Grade, Project, Student, Task
        from services import grade_service, project_service, student_service, task_service

        student_service.add_student(self.conn, Student("S001", "张三", "一班"))
        student_service.add_student(self.conn, Student("S002", "李四", "二班"))
        project_service.add_project(
            self.conn, Project(0, "测试项目", "项目描述", "王老师", "2030-01-01", 2)
        )
        project_service.join_project(self.conn, 1, "S001")
        grade_service.add_grade(self.conn, Grade(1, "S001", 88.0, "不错"))
        task_service.add_task(
            self.conn, Task(0, 1, "测试任务", assignee_id="S001", deadline="2030-01-01")
        )

        from ui.gui import App

        self.app = None
        try:
            self.app = App(self.conn)
        except tk.TclError as exc:  # 无图形显示环境（例如无 X11 的服务器）
            self.conn.close()
            self.skipTest(f"无图形显示环境，跳过图形界面测试：{exc}")
        self.app.withdraw()
        self.app.update_idletasks()

    def tearDown(self) -> None:
        """每个用例后：销毁窗口并关闭连接。"""
        if self.app is not None:
            self.app.destroy()
        self.conn.close()

    def test_pages_build_and_refresh(self) -> None:
        """验证六个功能页均可切换刷新，且表格能展示内存数据库中的示例数据。"""
        for key, page in self.app.pages.items():
            self.app.show_page(key)
            self.app.update_idletasks()
            self.assertTrue(page.winfo_exists(), f"页面 {key} 应存在")
        self.assertEqual(len(self.app.pages), 6)
        self.assertEqual(len(self.app.pages["students"].tree.get_children()), 2)
        self.assertEqual(len(self.app.pages["projects"].tree.get_children()), 1)
        self.assertEqual(len(self.app.pages["enrollments"].tree.get_children()), 1)
        self.assertEqual(len(self.app.pages["grades"].tree.get_children()), 1)
        self.assertEqual(len(self.app.pages["tasks"].tree.get_children()), 1)
        stats_page = self.app.pages["stats"]
        self.assertEqual(len(stats_page.member_tree.get_children()), 1)
        self.assertEqual(len(stats_page.rank_tree.get_children()), 1)
        self.assertEqual(len(stats_page.dist_tree.get_children()), 5)


if __name__ == "__main__":
    unittest.main(verbosity=2)
