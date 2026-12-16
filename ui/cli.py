"""命令行界面（CLI）。

分层约定（重要）：
- 本模块只做两件事：**读取用户输入**、**打印结果**；
- 所有数据读写一律调用 ``services`` 层函数，本文件不出现任何 SQL 语句，
  也不直接操作游标，保证业务规则只有一处实现；
- 用户输入错误（非数字、空值、非法选项）就地提示并返回上级，绝不让异常冒到顶层。
"""

from __future__ import annotations

import logging
import sqlite3
import unicodedata
from typing import Callable

from models import (
    PROJECT_STATUS_CHOICES,
    TASK_STATUS_CHOICES,
    Grade,
    Project,
    Student,
    Task,
)
from services import (
    grade_service,
    project_service,
    stats_service,
    student_service,
    task_service,
)
from utils.validators import ROLE_CHOICES

# ----------------------------------------------------------------------
# 菜单文本
# ----------------------------------------------------------------------
MAIN_MENU: str = """
============== 学生项目管理系统 ==============
  1. 学生信息管理
  2. 项目信息管理
  3. 学生选题管理
  4. 成绩管理
  5. 任务与进度管理
  6. 数据统计
  0. 退出系统
============================================="""

STUDENT_MENU: str = """
---------- 学生信息管理 ----------
  1. 新增学生
  2. 修改学生
  3. 删除学生
  4. 按学号查询
  5. 按姓名模糊查询
  6. 查看全部学生
  0. 返回上级
----------------------------------"""

PROJECT_MENU: str = """
---------- 项目信息管理 ----------
  1. 新增项目
  2. 修改项目
  3. 删除项目
  4. 条件筛选项目（名称 / 指导教师）
  5. 查看项目成员
  6. 修改项目状态
  0. 返回上级
----------------------------------"""

ENROLL_MENU: str = """
---------- 学生选题管理 ----------
  1. 学生选题（加入项目）
  2. 修改组内角色
  3. 查看某项目成员
  0. 返回上级
----------------------------------"""

GRADE_MENU: str = """
---------- 成绩管理 ----------
  1. 录入成绩
  2. 修改成绩
  3. 删除成绩
  4. 按学号查询成绩
  5. 按项目查看成绩
  6. 查看某项目未录成绩的成员
  0. 返回上级
------------------------------"""

TASK_MENU: str = """
---------- 任务与进度管理 ----------
  1. 新增任务
  2. 修改任务
  3. 删除任务
  4. 查看任务（可按项目/状态筛选）
  5. 流转任务状态
  6. 查看逾期任务
  0. 返回上级
----------------------------------"""

STATS_MENU: str = """
---------- 数据统计 ----------
  1. 各项目参与学生人数
  2. 各班级人数与项目平均成绩
  3. 成绩排名
  4. 成绩分布（最高/最低/平均分）
  5. 项目状态概览
  0. 返回上级
------------------------------"""


# ----------------------------------------------------------------------
# 输入辅助：所有输入错误都在这一层被吃掉
# ----------------------------------------------------------------------
def _read(prompt: str) -> str:
    """读取一行输入并去掉首尾空白。

    :param prompt: 提示文字
    :return: 用户输入（可能为空串）
    """
    return input(prompt).strip()


def _read_optional(prompt: str, default: str) -> str:
    """读取可留空的输入，留空时返回默认值（用于"修改"场景保留原值）。

    :param prompt: 提示文字
    :param default: 用户留空时采用的默认值
    :return: 最终文本
    """
    raw: str = _read(f"{prompt}（留空保持「{default}」）：")
    return raw if raw else default


def _read_int(prompt: str, default: int | None = None) -> int | None:
    """读取整数输入。

    输入非数字时打印提示并返回 ``None``，由调用方终止本次操作，不抛异常。

    :param prompt: 提示文字
    :param default: 用户留空时采用的默认值
    :return: 合法整数；输入非法或留空且无默认值时返回 ``None``
    """
    raw: str = _read(prompt)
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError:
        print("  ! 输入无效：这里需要填写整数，已取消本次操作")
        return None


# ----------------------------------------------------------------------
# 输出辅助：按显示宽度对齐的表格
# ----------------------------------------------------------------------
def _text_width(text: str) -> int:
    """计算字符串的终端显示宽度（中文等全角字符按 2 列计算）。

    :param text: 待计算的文本
    :return: 显示宽度
    """
    width: int = 0
    for char in text:
        width += 2 if unicodedata.east_asian_width(char) in ("W", "F") else 1
    return width


def _pad(text: str, width: int) -> str:
    """在右侧补空格，使文本显示宽度达到 ``width``。

    :param text: 单元格文本
    :param width: 目标显示宽度
    :return: 补齐后的文本
    """
    return text + " " * max(0, width - _text_width(text))


def print_table(headers: list[str], rows: list[list[str]]) -> None:
    """打印格式化表格。

    :param headers: 表头
    :param rows: 数据行，每个元素的长度需与表头一致
    """
    if not rows:
        print("  （暂无数据）")
        return

    # 每列宽度 = 表头与各单元格显示宽度的最大值
    widths: list[int] = [
        max([_text_width(headers[i])] + [_text_width(row[i]) for row in rows])
        for i in range(len(headers))
    ]

    line: str = "+" + "+".join("-" * (width + 2) for width in widths) + "+"
    print("  " + line)
    print("  | " + " | ".join(_pad(h, widths[i]) for i, h in enumerate(headers)) + " |")
    print("  " + line)
    for row in rows:
        print("  | " + " | ".join(_pad(c, widths[i]) for i, c in enumerate(row)) + " |")
    print("  " + line)


def _print_students(students: list[Student]) -> None:
    """打印学生列表。

    :param students: 学生实体列表
    """
    print_table(
        ["学号", "姓名", "班级", "邮箱", "电话"],
        [
            [s.student_id, s.name, s.class_name or "-", s.email or "-", s.phone or "-"]
            for s in students
        ],
    )


def _print_projects(projects: list[Project]) -> None:
    """打印项目列表。

    :param projects: 项目实体列表
    """
    print_table(
        ["编号", "项目名称", "指导教师", "截止日期", "名额", "状态"],
        [
            [
                str(p.project_id),
                p.title,
                p.teacher or "-",
                p.deadline or "-",
                "不限" if p.is_unlimited else str(p.capacity),
                p.status,
            ]
            for p in projects
        ],
    )


def _print_members(members: list[tuple[Student, str]]) -> None:
    """打印项目成员及其角色。

    :param members: ``(学生实体, 角色)`` 列表
    """
    print_table(
        ["学号", "姓名", "班级", "组内角色"],
        [[s.student_id, s.name, s.class_name or "-", role] for s, role in members],
    )


def _print_grades(conn: sqlite3.Connection, grades: list[Grade]) -> None:
    """打印成绩列表，附带学生姓名与项目名称。

    :param conn: 数据库连接（用于关联查询姓名与项目名）
    :param grades: 成绩实体列表
    """
    rows: list[list[str]] = []
    for g in grades:
        student: Student | None = student_service.get_student(conn, g.student_id)
        project: Project | None = project_service.get_project(conn, g.project_id)
        name: str = student.name if student else "-"
        title: str = project.title if project else str(g.project_id)
        rows.append(
            [
                str(g.project_id),
                title,
                g.student_id,
                name,
                f"{g.score:.1f}",
                "及格" if g.is_pass else "不及格",
                g.comment or "-",
            ]
        )
    print_table(
        ["项目编号", "项目名称", "学号", "姓名", "分数", "是否及格", "评语"],
        rows,
    )


def _print_tasks(conn: sqlite3.Connection, tasks: list[Task]) -> None:
    """打印任务列表，附带所属项目名称与负责人姓名，并标注逾期。

    :param conn: 数据库连接
    :param tasks: 任务实体列表
    """
    rows: list[list[str]] = []
    for t in tasks:
        project: Project | None = project_service.get_project(conn, t.project_id)
        owner: Student | None = (
            student_service.get_student(conn, t.assignee_id) if t.assignee_id else None
        )
        title: str = project.title if project else str(t.project_id)
        owner_name: str = owner.name if owner else ("-" if not t.assignee_id else t.assignee_id)
        mark: str = "（逾期）" if t.is_overdue() else ""
        rows.append(
            [
                str(t.task_id),
                title,
                t.title,
                owner_name,
                t.deadline or "-",
                t.status + mark,
            ]
        )
    print_table(
        ["任务编号", "所属项目", "任务名称", "负责人", "截止日期", "状态"],
        rows,
    )


# ----------------------------------------------------------------------
# 学生信息管理
# ----------------------------------------------------------------------
def _add_student(conn: sqlite3.Connection) -> None:
    """新增学生：读 5 个字段后交给 service。"""
    print("\n[新增学生]")
    student_id: str = _read("学号：")
    name: str = _read("姓名：")
    if not student_id or not name:
        print("  ! 学号和姓名不能为空，已取消本次操作")
        return

    student = Student(
        student_id=student_id,
        name=name,
        class_name=_read("班级："),
        email=_read("邮箱："),
        phone=_read("电话："),
    )
    _report(student_service.add_student(conn, student), "新增学生成功", "新增学生失败")


def _update_student(conn: sqlite3.Connection) -> None:
    """修改学生信息：先按学号查出原记录，逐项询问，留空保留原值。"""
    print("\n[修改学生]")
    student_id: str = _read("要修改的学号：")
    if not student_id:
        print("  ! 学号不能为空，已取消本次操作")
        return

    current: Student | None = student_service.get_student(conn, student_id)
    if current is None:
        print(f"  ! 未找到学号 {student_id} 的学生")
        return

    print(f"  当前：{current.name} / {current.class_name or '-'} / "
          f"{current.email or '-'} / {current.phone or '-'}")
    updated = Student(
        student_id=current.student_id,
        name=_read_optional("姓名", current.name),
        class_name=_read_optional("班级", current.class_name),
        email=_read_optional("邮箱", current.email),
        phone=_read_optional("电话", current.phone),
    )
    _report(student_service.update_student(conn, updated), "修改成功", "修改失败")


def _delete_student(conn: sqlite3.Connection) -> None:
    """删除学生（连带清除其选题与成绩）。"""
    print("\n[删除学生]")
    student_id: str = _read("要删除的学号：")
    if not student_id:
        print("  ! 学号不能为空，已取消本次操作")
        return

    current: Student | None = student_service.get_student(conn, student_id)
    if current is None:
        print(f"  ! 未找到学号 {student_id} 的学生")
        return

    confirm: str = _read(f"确认删除「{current.name}」及其选题记录？(y/N)：").lower()
    if confirm != "y":
        print("  已取消")
        return
    _report(student_service.delete_student(conn, student_id), "删除成功", "删除失败")


def _query_student_by_id(conn: sqlite3.Connection) -> None:
    """按学号精确查询。"""
    print("\n[按学号查询]")
    student_id: str = _read("学号：")
    if not student_id:
        print("  ! 学号不能为空，已取消本次操作")
        return

    student: Student | None = student_service.get_student(conn, student_id)
    if student is None:
        print(f"  ! 没有学号为 {student_id} 的学生")
        return
    _print_students([student])


def _search_students(conn: sqlite3.Connection) -> None:
    """按姓名模糊查询。"""
    print("\n[按姓名模糊查询]")
    keyword: str = _read("姓名关键词（直接回车查全部）：")
    students: list[Student] = student_service.search_students_by_name(conn, keyword)
    if not students:
        print(f"  ! 没有找到姓名包含「{keyword}」的学生" if keyword else "  ! 学生表还是空的")
        return
    _print_students(students)


def manage_students(conn: sqlite3.Connection) -> None:
    """学生信息管理子菜单循环。

    :param conn: 数据库连接
    """
    actions = {
        "1": _add_student,
        "2": _update_student,
        "3": _delete_student,
        "4": _query_student_by_id,
        "5": _search_students,
        "6": lambda c: _print_or_hint(student_service.list_students(c), "学生表还是空的"),
    }
    _submenu_loop(conn, STUDENT_MENU, actions)


# ----------------------------------------------------------------------
# 项目信息管理
# ----------------------------------------------------------------------
def _add_project(conn: sqlite3.Connection) -> None:
    """新增项目。"""
    print("\n[新增项目]")
    title: str = _read("项目名称：")
    teacher: str = _read("指导教师：")
    if not title or not teacher:
        print("  ! 项目名称和指导教师不能为空，已取消本次操作")
        return

    capacity: int | None = _read_int("名额（0 表示不限，留空默认 0）：", default=0)
    if capacity is None:
        return

    status: str = _read(
        f"项目状态 {'/'.join(PROJECT_STATUS_CHOICES)}（留空默认进行中）："
    ) or "进行中"

    project = Project(
        project_id=0,
        title=title,
        description=_read("项目简介："),
        teacher=teacher,
        deadline=_read("截止日期（YYYY-MM-DD）："),
        capacity=capacity,
        status=status,
    )
    _report(project_service.add_project(conn, project), "新增项目成功", "新增项目失败")


def _update_project(conn: sqlite3.Connection) -> None:
    """修改项目信息。"""
    print("\n[修改项目]")
    project_id: int | None = _read_int("项目编号：")
    if project_id is None:
        return

    current: Project | None = project_service.get_project(conn, project_id)
    if current is None:
        print(f"  ! 未找到编号 {project_id} 的项目")
        return

    print(f"  当前：{current.title} / {current.teacher} / "
          f"名额 {'不限' if current.is_unlimited else current.capacity} / "
          f"状态 {current.status}")
    capacity: int | None = _read_int(
        f"名额（0 不限，留空保持 {current.capacity}）：", default=current.capacity
    )
    if capacity is None:
        return

    updated = Project(
        project_id=current.project_id,
        title=_read_optional("项目名称", current.title),
        description=_read_optional("项目简介", current.description),
        teacher=_read_optional("指导教师", current.teacher),
        deadline=_read_optional("截止日期", current.deadline),
        capacity=capacity,
        status=_read_optional("项目状态", current.status),
    )
    _report(project_service.update_project(conn, updated), "修改成功", "修改失败")


def _delete_project(conn: sqlite3.Connection) -> None:
    """删除项目。"""
    print("\n[删除项目]")
    project_id: int | None = _read_int("要删除的项目编号：")
    if project_id is None:
        return

    current: Project | None = project_service.get_project(conn, project_id)
    if current is None:
        print(f"  ! 未找到编号 {project_id} 的项目")
        return

    confirm: str = _read(f"确认删除「{current.title}」及其选题、任务、成绩？(y/N)：").lower()
    if confirm != "y":
        print("  已取消")
        return
    _report(project_service.delete_project(conn, project_id), "删除成功", "删除失败")


def _search_projects(conn: sqlite3.Connection) -> None:
    """按名称、指导教师筛选项目。"""
    print("\n[条件筛选项目]（两项都留空则列出全部）")
    title: str = _read("项目名称关键词：")
    teacher: str = _read("指导教师关键词：")
    projects: list[Project] = project_service.search_projects(conn, title=title, teacher=teacher)
    if not projects:
        print("  ! 没有符合条件的项目")
        return
    _print_projects(projects)


def _view_members(conn: sqlite3.Connection) -> None:
    """打印指定项目的成员表。"""
    print("\n[项目成员]")
    project_id: int | None = _read_int("项目编号：")
    if project_id is None:
        return

    project: Project | None = project_service.get_project(conn, project_id)
    if project is None:
        print(f"  ! 未找到编号 {project_id} 的项目")
        return

    members = project_service.list_project_members(conn, project_id)
    total: int = project_service.count_members(conn, project_id)
    cap_text: str = "不限" if project.is_unlimited else str(project.capacity)
    print(f"  {project.title}（{project.teacher}）  人数 {total}/{cap_text}")
    if not members:
        print("  ! 该项目还没有学生选题")
        return
    _print_members(members)


def _change_project_status(conn: sqlite3.Connection) -> None:
    """单独修改项目状态（不触动其它字段）。"""
    print("\n[修改项目状态]")
    project_id: int | None = _read_int("项目编号：")
    if project_id is None:
        return
    current: Project | None = project_service.get_project(conn, project_id)
    if current is None:
        print(f"  ! 未找到编号 {project_id} 的项目")
        return
    print(f"  项目「{current.title}」当前状态：{current.status}")
    status: str = _read(f"新状态 {'/'.join(PROJECT_STATUS_CHOICES)}：")
    _report(
        project_service.set_project_status(conn, project_id, status),
        "状态修改成功",
        "状态修改失败",
    )


def manage_projects(conn: sqlite3.Connection) -> None:
    """项目信息管理子菜单循环。

    :param conn: 数据库连接
    """
    actions = {
        "1": _add_project,
        "2": _update_project,
        "3": _delete_project,
        "4": _search_projects,
        "5": _view_members,
        "6": _change_project_status,
    }
    _submenu_loop(conn, PROJECT_MENU, actions)


# ----------------------------------------------------------------------
# 学生选题管理
# ----------------------------------------------------------------------
def _join_project(conn: sqlite3.Connection) -> None:
    """学生选题：先列出项目方便选择，再调用 service 做名额与重复校验。"""
    print("\n[学生选题]")
    projects: list[Project] = project_service.search_projects(conn)
    if not projects:
        print("  ! 还没有任何项目，请先在「项目信息管理」中新增")
        return
    _print_projects(projects)

    student_id: str = _read("学号：")
    project_id: int | None = _read_int("项目编号：")
    if not student_id or project_id is None:
        print("  ! 学号或项目编号为空，已取消本次操作")
        return

    role: str = _read(f"组内角色 {'/'.join(ROLE_CHOICES)}（留空默认组员）：")
    role = role if role else project_service.ROLE_MEMBER
    _report(
        project_service.join_project(conn, project_id, student_id, role),
        "选题成功",
        "选题失败",
    )


def _change_role(conn: sqlite3.Connection) -> None:
    """修改组内角色。"""
    print("\n[修改组内角色]")
    student_id: str = _read("学号：")
    project_id: int | None = _read_int("项目编号：")
    if not student_id or project_id is None:
        print("  ! 学号或项目编号为空，已取消本次操作")
        return

    role: str = _read(f"新角色 {'/'.join(ROLE_CHOICES)}：")
    _report(
        project_service.update_member_role(conn, project_id, student_id, role),
        "角色修改成功",
        "角色修改失败",
    )


def manage_enrollments(conn: sqlite3.Connection) -> None:
    """学生选题管理子菜单循环。

    :param conn: 数据库连接
    """
    actions = {
        "1": _join_project,
        "2": _change_role,
        "3": _view_members,
    }
    _submenu_loop(conn, ENROLL_MENU, actions)


# ----------------------------------------------------------------------
# 成绩管理
# ----------------------------------------------------------------------
def _read_score(prompt: str) -> float | None:
    """读取分数：非数字或越界时提示并取消，不让异常冒到顶层。"""
    raw: str = _read(prompt)
    try:
        value: float = float(raw)
    except ValueError:
        print("  ! 分数必须是数字，已取消本次操作")
        return None
    if not (0.0 <= value <= 100.0):
        print("  ! 分数必须在 0 ~ 100 之间，已取消本次操作")
        return None
    return value


def _add_grade(conn: sqlite3.Connection) -> None:
    """录入成绩。"""
    print("\n[录入成绩]")
    projects: list[Project] = project_service.search_projects(conn)
    if not projects:
        print("  ! 还没有项目，请先新增项目并安排学生选题")
        return
    _print_projects(projects)

    project_id: int | None = _read_int("项目编号：")
    if project_id is None:
        return
    student_id: str = _read("学号：")
    if not student_id:
        print("  ! 学号不能为空，已取消本次操作")
        return
    score: float | None = _read_score("分数（0~100）：")
    if score is None:
        return

    grade = Grade(
        project_id=project_id,
        student_id=student_id,
        score=score,
        comment=_read("评语（可留空）："),
    )
    _report(grade_service.add_grade(conn, grade), "成绩录入成功", "成绩录入失败")


def _update_grade(conn: sqlite3.Connection) -> None:
    """修改成绩：读出原值，留空项保持不变。"""
    print("\n[修改成绩]")
    project_id: int | None = _read_int("项目编号：")
    if project_id is None:
        return
    student_id: str = _read("学号：")
    if not student_id:
        print("  ! 学号不能为空，已取消本次操作")
        return

    current: Grade | None = grade_service.get_grade(conn, project_id, student_id)
    if current is None:
        print(f"  ! 项目 {project_id} 下学号 {student_id} 尚无成绩记录")
        return
    print(f"  当前：{current.score:.1f} 分 / 评语：{current.comment or '-'}")

    raw: str = _read(f"新分数（留空保持 {current.score:.1f}）：")
    if raw:
        try:
            score: float = float(raw)
        except ValueError:
            print("  ! 分数必须是数字，已取消本次操作")
            return
        if not (0.0 <= score <= 100.0):
            print("  ! 分数必须在 0 ~ 100 之间，已取消本次操作")
            return
    else:
        score = current.score

    updated = Grade(
        project_id=project_id,
        student_id=student_id,
        score=score,
        comment=_read_optional("评语", current.comment),
    )
    _report(grade_service.update_grade(conn, updated), "修改成功", "修改失败")


def _delete_grade(conn: sqlite3.Connection) -> None:
    """删除成绩。"""
    print("\n[删除成绩]")
    project_id: int | None = _read_int("项目编号：")
    if project_id is None:
        return
    student_id: str = _read("学号：")
    if not student_id:
        print("  ! 学号不能为空，已取消本次操作")
        return
    current: Grade | None = grade_service.get_grade(conn, project_id, student_id)
    if current is None:
        print(f"  ! 项目 {project_id} 下学号 {student_id} 尚无成绩记录")
        return
    confirm: str = _read(
        f"确认删除学号 {student_id} 在项目 {project_id} 的成绩（{current.score:.1f} 分）？(y/N)："
    ).lower()
    if confirm != "y":
        print("  已取消")
        return
    _report(
        grade_service.delete_grade(conn, project_id, student_id),
        "删除成功",
        "删除失败",
    )


def _query_grade_by_student(conn: sqlite3.Connection) -> None:
    """按学号查询该学生的全部成绩。"""
    print("\n[按学号查询成绩]")
    student_id: str = _read("学号：")
    if not student_id:
        print("  ! 学号不能为空，已取消本次操作")
        return
    grades: list[Grade] = grade_service.list_grades(conn, student_id=student_id)
    if not grades:
        print(f"  ! 学号 {student_id} 还没有成绩记录")
        return
    _print_grades(conn, grades)


def _view_project_grades(conn: sqlite3.Connection) -> None:
    """按项目查看全部成绩。"""
    print("\n[按项目查看成绩]")
    project_id: int | None = _read_int("项目编号（直接回车查看全部）：", default=None)
    grades: list[Grade] = grade_service.list_grades(conn, project_id=project_id)
    if not grades:
        print("  ! 还没有成绩记录")
        return
    _print_grades(conn, grades)


def _view_ungraded(conn: sqlite3.Connection) -> None:
    """查看某项目尚未录入成绩的选题成员。"""
    print("\n[未录入成绩的成员]")
    project_id: int | None = _read_int("项目编号：")
    if project_id is None:
        return
    ids: list[str] = grade_service.list_ungraded_members(conn, project_id)
    if not ids:
        print("  ! 该项目没有未录成绩的成员（或项目不存在/无人选题）")
        return
    students: list[Student] = [
        s for sid in ids if (s := student_service.get_student(conn, sid)) is not None
    ]
    _print_students(students)


def manage_grades(conn: sqlite3.Connection) -> None:
    """成绩管理子菜单循环。"""
    actions = {
        "1": _add_grade,
        "2": _update_grade,
        "3": _delete_grade,
        "4": _query_grade_by_student,
        "5": _view_project_grades,
        "6": _view_ungraded,
    }
    _submenu_loop(conn, GRADE_MENU, actions)


# ----------------------------------------------------------------------
# 任务与进度管理
# ----------------------------------------------------------------------
def _add_task(conn: sqlite3.Connection) -> None:
    """新增任务。"""
    print("\n[新增任务]")
    projects: list[Project] = project_service.search_projects(conn)
    if not projects:
        print("  ! 还没有项目，请先新增项目")
        return
    _print_projects(projects)

    project_id: int | None = _read_int("所属项目编号：")
    if project_id is None:
        return
    title: str = _read("任务名称：")
    if not title:
        print("  ! 任务名称不能为空，已取消本次操作")
        return
    deadline: str = _read("截止日期（YYYY-MM-DD，可留空）：")
    assignee_id: str = _read("负责人学号（可留空）：")
    status: str = _read(
        f"初始状态 {'/'.join(TASK_STATUS_CHOICES)}（留空默认未开始）："
    ) or "未开始"

    task = Task(
        task_id=0,
        project_id=project_id,
        title=title,
        description=_read("任务详情（可留空）："),
        assignee_id=assignee_id,
        deadline=deadline,
        status=status,
    )
    _report(task_service.add_task(conn, task), "任务新增成功", "任务新增失败")


def _update_task(conn: sqlite3.Connection) -> None:
    """修改任务基本信息（状态请用状态流转入口）。"""
    print("\n[修改任务]")
    task_id: int | None = _read_int("任务编号：")
    if task_id is None:
        return
    current: Task | None = task_service.get_task(conn, task_id)
    if current is None:
        print(f"  ! 未找到编号 {task_id} 的任务")
        return

    updated = Task(
        task_id=current.task_id,
        project_id=current.project_id,
        title=_read_optional("任务名称", current.title),
        description=_read_optional("任务详情", current.description),
        assignee_id=_read_optional("负责人学号（留空表示不分配）", current.assignee_id),
        deadline=_read_optional("截止日期（留空表示无期限）", current.deadline),
        status=current.status,
    )
    _report(task_service.update_task(conn, updated), "修改成功", "修改失败")


def _delete_task(conn: sqlite3.Connection) -> None:
    """删除任务。"""
    print("\n[删除任务]")
    task_id: int | None = _read_int("要删除的任务编号：")
    if task_id is None:
        return
    current: Task | None = task_service.get_task(conn, task_id)
    if current is None:
        print(f"  ! 未找到编号 {task_id} 的任务")
        return
    confirm: str = _read(f"确认删除任务「{current.title}」？(y/N)：").lower()
    if confirm != "y":
        print("  已取消")
        return
    _report(task_service.delete_task(conn, task_id), "删除成功", "删除失败")


def _view_tasks(conn: sqlite3.Connection) -> None:
    """查看任务，可按项目编号与状态筛选。"""
    print("\n[查看任务]（两项都留空则列出全部）")
    raw_id: str = _read("项目编号（留空不限）：")
    project_id: int | None = None
    if raw_id:
        try:
            project_id = int(raw_id)
        except ValueError:
            print("  ! 项目编号需为整数，已忽略该筛选条件")
    status: str = _read(f"状态筛选 {'/'.join(TASK_STATUS_CHOICES)}（留空不限）：")
    tasks: list[Task] = task_service.list_tasks(conn, project_id=project_id, status=status)
    if not tasks:
        print("  ! 没有符合条件的任务")
        return
    _print_tasks(conn, tasks)


def _change_task_status(conn: sqlite3.Connection) -> None:
    """流转任务状态，含合法性校验。"""
    print("\n[流转任务状态]")
    tasks: list[Task] = task_service.list_tasks(conn)
    if not tasks:
        print("  ! 还没有任务")
        return
    _print_tasks(conn, tasks)
    task_id: int | None = _read_int("任务编号：")
    if task_id is None:
        return
    current: Task | None = task_service.get_task(conn, task_id)
    if current is None:
        print(f"  ! 未找到编号 {task_id} 的任务")
        return
    print(f"  任务「{current.title}」当前状态：{current.status}")
    status: str = _read(f"新状态 {'/'.join(TASK_STATUS_CHOICES)}：")
    _report(
        task_service.set_task_status(conn, task_id, status),
        "状态流转成功",
        "状态流转失败",
    )


def _view_overdue_tasks(conn: sqlite3.Connection) -> None:
    """列出逾期任务。"""
    print("\n[逾期任务]")
    tasks: list[Task] = task_service.list_overdue_tasks(conn)
    if not tasks:
        print("  ! 当前没有逾期任务")
        return
    _print_tasks(conn, tasks)


def manage_tasks(conn: sqlite3.Connection) -> None:
    """任务与进度管理子菜单循环。"""
    actions = {
        "1": _add_task,
        "2": _update_task,
        "3": _delete_task,
        "4": _view_tasks,
        "5": _change_task_status,
        "6": _view_overdue_tasks,
    }
    _submenu_loop(conn, TASK_MENU, actions)


# ----------------------------------------------------------------------
# 数据统计
# ----------------------------------------------------------------------
def _show_project_member_stats(conn: sqlite3.Connection) -> None:
    """打印各项目参与人数。"""
    print("\n[各项目参与学生人数]")
    stats = stats_service.count_students_per_project(conn)
    if not stats:
        print("  ! 还没有项目数据")
        return

    print_table(
        ["编号", "项目名称", "参与人数", "名额"],
        [
            [
                str(s.project_id),
                s.title,
                str(s.member_count),
                "不限" if s.capacity <= 0 else str(s.capacity),
            ]
            for s in stats
        ],
    )


def _show_class_stats(conn: sqlite3.Connection) -> None:
    """打印各班级人数与平均成绩。"""
    print("\n[各班级人数与项目平均成绩]")
    stats = stats_service.class_statistics(conn)
    if not stats:
        print("  ! 还没有学生数据")
        return

    print_table(
        ["班级", "学生人数", "平均成绩"],
        [
            [
                s.class_name or "（未填班级）",
                str(s.student_count),
                "-" if s.avg_score is None else f"{s.avg_score:.2f}",
            ]
            for s in stats
        ],
    )


def _show_grade_ranking(conn: sqlite3.Connection) -> None:
    """打印成绩排名（可限定项目）。"""
    print("\n[成绩排名]")
    raw_id: str = _read("项目编号（留空查全部）：")
    project_id: int | None = None
    if raw_id:
        try:
            project_id = int(raw_id)
        except ValueError:
            print("  ! 项目编号需为整数，已按全部项目统计")
    ranking = stats_service.grade_ranking(conn, project_id=project_id)
    if not ranking:
        print("  ! 还没有成绩数据")
        return
    print_table(
        ["名次", "学号", "姓名", "项目编号", "项目名称", "分数"],
        [
            [
                str(r.rank),
                r.student_id,
                r.name,
                str(r.project_id),
                r.title,
                f"{r.score:.1f}",
            ]
            for r in ranking
        ],
    )


def _show_score_distribution(conn: sqlite3.Connection) -> None:
    """打印最高分、最低分、平均分与分数分布。"""
    print("\n[成绩分布]（留空统计全部）")
    raw_id: str = _read("项目编号：")
    project_id: int | None = None
    if raw_id:
        try:
            project_id = int(raw_id)
        except ValueError:
            print("  ! 项目编号需为整数，已按全部项目统计")
    dist = stats_service.score_distribution(conn, project_id=project_id)
    if dist.count == 0:
        print("  ! 还没有成绩数据")
        return
    print(f"  成绩条数：{dist.count}    平均分：{dist.avg_score:.2f}    "
          f"最高分：{dist.max_score:.1f}    最低分：{dist.min_score:.1f}")
    print_table(
        ["分数段", "人数", "分布"],
        [
            [label, str(count), "█" * count]
            for label, count in dist.buckets.items()
        ],
    )


def _show_project_status_stats(conn: sqlite3.Connection) -> None:
    """打印各状态下的项目数量。"""
    print("\n[项目状态概览]")
    stats: list[tuple[str, int]] = project_service.count_projects_by_status(conn)
    print_table(
        ["状态", "项目数"],
        [[status, str(count)] for status, count in stats],
    )


def show_statistics(conn: sqlite3.Connection) -> None:
    """数据统计子菜单循环。

    :param conn: 数据库连接
    """
    actions = {
        "1": _show_project_member_stats,
        "2": _show_class_stats,
        "3": _show_grade_ranking,
        "4": _show_score_distribution,
        "5": _show_project_status_stats,
    }
    _submenu_loop(conn, STATS_MENU, actions)


# ----------------------------------------------------------------------
# 通用子菜单 / 顶层入口
# ----------------------------------------------------------------------
def _report(ok: bool, ok_text: str, fail_text: str) -> None:
    """统一打印 service 的布尔返回值。

    :param ok: service 返回的成功标志
    :param ok_text: 成功时的提示
    :param fail_text: 失败时的提示（具体原因由 service 的日志输出）
    """
    print(f"  {'[OK]' if ok else '[失败]'} {ok_text if ok else fail_text}")


def _print_or_hint(items: list[Student], hint: str) -> None:
    """打印学生列表，为空时给提示。

    :param items: 学生列表
    :param hint: 为空时的提示文字
    """
    if not items:
        print(f"  ! {hint}")
        return
    _print_students(items)


def _submenu_loop(
    conn: sqlite3.Connection,
    menu_text: str,
    actions: dict[str, Callable[[sqlite3.Connection], None]],
) -> None:
    """通用子菜单循环。

    :param conn: 数据库连接
    :param menu_text: 菜单文本
    :param actions: 选项编号 -> 处理函数
    """
    while True:
        print(menu_text)
        try:
            choice: str = _read("请选择：")
        except (EOFError, KeyboardInterrupt):
            print("\n  已返回主菜单")
            return

        if choice in ("0", ""):
            return
        action = actions.get(choice)
        if action is None:
            print("  ! 没有这个选项，请重新输入")
            continue
        try:
            action(conn)
        except (EOFError, KeyboardInterrupt):
            print("\n  已返回上级菜单")
            return
        except Exception as exc:                     # 兜底，保证界面不崩
            logging.getLogger(__name__).error("界面操作异常：%s", exc)
            print(f"  ! 操作没有完成：{exc}")


def run(conn: sqlite3.Connection) -> None:
    """CLI 主循环：展示主菜单并分发到各子菜单。

    :param conn: 数据库连接
    """
    # 让 service 层的告警（失败原因）直接显示在终端
    logging.basicConfig(level=logging.WARNING, format="    原因：%(message)s")

    actions = {
        "1": manage_students,
        "2": manage_projects,
        "3": manage_enrollments,
        "4": manage_grades,
        "5": manage_tasks,
        "6": show_statistics,
    }
    while True:
        print(MAIN_MENU)
        try:
            choice: str = _read("请选择：")
        except (EOFError, KeyboardInterrupt):
            print("\n已退出系统")
            return

        if choice in ("0", "q", "Q"):
            print("已退出系统，再见。")
            return
        action = actions.get(choice)
        if action is None:
            print("  ! 请输入 0-6 之间的编号")
            continue
        try:
            action(conn)
        except (EOFError, KeyboardInterrupt):
            print("\n  已返回主菜单")
        except Exception as exc:                     # 兜底，保证界面不崩
            logging.getLogger(__name__).error("界面操作异常：%s", exc)
            print(f"  ! 操作没有完成：{exc}")