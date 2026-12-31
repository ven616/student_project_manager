"""Tkinter 图形界面。

分层约定：
- 本模块只负责界面布局、输入采集与结果展示；
- 所有数据读写一律调用 ``services`` 层函数，本文件不出现任何 SQL；
- 输入合法性优先调用 ``utils.validators``，业务规则由 services 层最终把关；
- 任何操作失败都通过提示框或状态栏告知用户，不让异常终止程序。
"""

from __future__ import annotations

import logging
import sqlite3
import tkinter as tk
from datetime import date
from tkinter import messagebox, ttk
from typing import Any

from models import (
    PROJECT_STATUS_CHOICES,
    TASK_STATUS_CHOICES,
    TASK_STATUS_TRANSITIONS,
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
from utils.validators import (
    ROLE_CHOICES,
    is_valid_capacity,
    is_valid_date,
    is_valid_name,
    is_valid_score,
    is_valid_student_id,
    normalize_text,
)

logger = logging.getLogger(__name__)

APP_TITLE: str = "学生项目管理系统"
WINDOW_SIZE: str = "1180x740"
FONT_FAMILY: str = "Microsoft YaHei UI"
COLOR_HEADER_BG: str = "#1e3a8a"
COLOR_SIDEBAR_BG: str = "#e8eef7"
COLOR_ACTIVE_BG: str = "#2563eb"
COLOR_PAGE_BG: str = "#f5f7fb"
COLOR_MUTED: str = "#64748b"

# 表格列定义：(列标识, 表头文字, 初始宽度)
ColumnSpec = tuple[str, str, int]


# ----------------------------------------------------------------------
# 通用辅助
# ----------------------------------------------------------------------
def _center_window(window: tk.Misc, parent: tk.Misc, width: int, height: int) -> None:
    """将窗口居中显示在父窗口上方。

    :param window: 待定位的窗口
    :param parent: 父窗口（所属页面或主窗口）
    :param width: 目标宽度
    :param height: 目标高度
    """
    root: tk.Misc = parent.winfo_toplevel()
    root.update_idletasks()
    x: int = root.winfo_rootx() + max((root.winfo_width() - width) // 2, 0)
    y: int = root.winfo_rooty() + max((root.winfo_height() - height) // 2, 0)
    window.geometry(f"{width}x{height}+{x}+{y}")  # type: ignore[attr-defined]


def _project_display(project: Project) -> str:
    """项目在下拉框中的显示文本（带编号避免同名项目混淆）。"""
    return f"[{project.project_id}] {project.title}"


def _student_display(student: Student) -> str:
    """学生在下拉框中的显示文本。"""
    return f"{student.student_id} - {student.name}"


def _create_tree(
    parent: tk.Misc,
    columns: tuple[ColumnSpec, ...],
    height: int = 14,
) -> ttk.Treeview:
    """在容器内创建带垂直滚动条的表格，并填满容器。

    :param parent: 容器
    :param columns: 列定义元组
    :param height: 可见行数
    :return: 配置好的 Treeview
    """
    tree: ttk.Treeview = ttk.Treeview(
        parent,
        columns=[column[0] for column in columns],
        show="headings",
        height=height,
        selectmode="browse",
    )
    for column_id, heading, width in columns:
        tree.heading(column_id, text=heading)
        tree.column(column_id, width=width, minwidth=60, anchor="w", stretch=True)
    scrollbar: ttk.Scrollbar = ttk.Scrollbar(parent, orient="vertical", command=tree.yview)
    tree.configure(yscrollcommand=scrollbar.set)
    tree.pack(side="left", fill="both", expand=True)
    scrollbar.pack(side="right", fill="y")
    return tree


def _add_page_header(parent: ttk.Frame, title: str, description: str) -> None:
    """为页面添加标题与说明文字。"""
    ttk.Label(parent, text=title, font=(FONT_FAMILY, 15, "bold")).pack(anchor="w")
    ttk.Label(parent, text=description, foreground=COLOR_MUTED).pack(anchor="w", pady=(2, 12))


def _selected_id(page: tk.Misc, tree: ttk.Treeview) -> str | None:
    """获取表格当前选中行的 iid；未选中时弹提示并返回 ``None``。"""
    selection: tuple[str, ...] = tree.selection()
    if not selection:
        messagebox.showinfo("提示", "请先在列表中选择一条记录。", parent=page)
        return None
    return selection[0]


# ----------------------------------------------------------------------
# 对话框
# ----------------------------------------------------------------------
class _FormDialog(tk.Toplevel):
    """模态表单对话框基类。

    统一负责窗口居中、模态控制、取消按钮与"保存/确定"按钮；
    子类只需实现 ``_build_fields`` 与 ``_submit``，并把结果写入 ``self.result``。
    """

    def __init__(
        self,
        parent: tk.Misc,
        title: str,
        width: int = 460,
        height: int = 360,
        ok_text: str = "保存",
    ) -> None:
        super().__init__(parent)
        self.withdraw()  # 布局完成后再显示，避免窗口闪现到左上角
        self.title(title)
        self.resizable(False, False)
        self.result: Any = None
        self._body: ttk.Frame = ttk.Frame(self, padding=(18, 14))
        self._body.pack(fill="both", expand=True)
        self._body.columnconfigure(1, weight=1)
        self._row: int = 0
        self._build_fields()
        self._build_buttons(ok_text)
        self.protocol("WM_DELETE_WINDOW", self._cancel)
        self.bind("<Escape>", lambda _event: self._cancel())
        self.update_idletasks()
        _center_window(self, parent.winfo_toplevel(), width, height)
        self.deiconify()
        self.transient(parent.winfo_toplevel())
        self.grab_set()
        self.focus_set()

    def _add_row(
        self,
        label: str,
        widget: tk.Widget,
        pady: int = 6,
        label_sticky: str = "e",
    ) -> None:
        """向表单添加一行：左侧标签，右侧输入控件。"""
        ttk.Label(self._body, text=label).grid(
            row=self._row, column=0, sticky=label_sticky, padx=(0, 12), pady=pady
        )
        widget.grid(row=self._row, column=1, sticky="ew", pady=pady)
        self._row += 1

    def _build_buttons(self, ok_text: str) -> None:
        buttons: ttk.Frame = ttk.Frame(self._body)
        buttons.grid(row=self._row, column=0, columnspan=2, sticky="e", pady=(18, 0))
        ttk.Button(buttons, text="取消", command=self._cancel).pack(side="right", padx=(8, 0))
        ttk.Button(buttons, text=ok_text, command=self._submit).pack(side="right")

    def _build_fields(self) -> None:
        raise NotImplementedError

    def _submit(self) -> None:
        raise NotImplementedError

    def _cancel(self) -> None:
        self.result = None
        self.destroy()

    def show(self) -> Any:
        """等待对话框关闭并返回结果（取消时为 ``None``）。"""
        self.wait_window()
        return self.result


class StudentDialog(_FormDialog):
    """新增 / 修改学生对话框。"""

    def __init__(
        self, parent: tk.Misc, conn: sqlite3.Connection, student: Student | None = None
    ) -> None:
        self.conn: sqlite3.Connection = conn
        self.student: Student | None = student
        self._editing: bool = student is not None
        super().__init__(
            parent,
            "修改学生" if self._editing else "新增学生",
            width=440,
            height=350,
        )

    def _build_fields(self) -> None:
        s: Student | None = self.student
        self.id_var: tk.StringVar = tk.StringVar(value=s.student_id if s else "")
        self.name_var: tk.StringVar = tk.StringVar(value=s.name if s else "")
        self.class_var: tk.StringVar = tk.StringVar(value=s.class_name if s else "")
        self.email_var: tk.StringVar = tk.StringVar(value=s.email if s else "")
        self.phone_var: tk.StringVar = tk.StringVar(value=s.phone if s else "")

        id_entry: ttk.Entry = ttk.Entry(self._body, textvariable=self.id_var)
        if self._editing:
            # 学号是主键，修改学生信息时不允许改动，避免破坏成绩与选题的外键关联
            id_entry.configure(state="readonly")
        self._add_row("学号 *：", id_entry)
        self._add_row("姓名 *：", ttk.Entry(self._body, textvariable=self.name_var))
        self._add_row("班级：", ttk.Entry(self._body, textvariable=self.class_var))
        self._add_row("邮箱：", ttk.Entry(self._body, textvariable=self.email_var))
        self._add_row("联系电话：", ttk.Entry(self._body, textvariable=self.phone_var))

    def _submit(self) -> None:
        student_id: str = normalize_text(self.id_var.get())
        name: str = normalize_text(self.name_var.get())
        if not is_valid_student_id(student_id):
            messagebox.showwarning("输入有误", "学号不能为空，且长度不超过 32 个字符。", parent=self)
            return
        if not is_valid_name(name):
            messagebox.showwarning("输入有误", "姓名不能为空。", parent=self)
            return
        student: Student = Student(
            student_id=student_id,
            name=name,
            class_name=normalize_text(self.class_var.get()),
            email=normalize_text(self.email_var.get()),
            phone=normalize_text(self.phone_var.get()),
        )
        if self._editing:
            ok: bool = student_service.update_student(self.conn, student)
            fail_text: str = "修改失败：该学生可能已被删除或信息不合法。"
        else:
            ok = student_service.add_student(self.conn, student)
            fail_text = "新增失败：学号已存在或信息不合法。"
        if not ok:
            messagebox.showwarning("保存失败", fail_text, parent=self)
            return
        self.result = student
        self.destroy()


class ProjectDialog(_FormDialog):
    """新增 / 修改项目对话框。"""

    def __init__(
        self, parent: tk.Misc, conn: sqlite3.Connection, project: Project | None = None
    ) -> None:
        self.conn: sqlite3.Connection = conn
        self.project: Project | None = project
        self._editing: bool = project is not None
        super().__init__(
            parent,
            "修改项目" if self._editing else "新增项目",
            width=500,
            height=465,
        )

    def _build_fields(self) -> None:
        p: Project | None = self.project
        self.title_var: tk.StringVar = tk.StringVar(value=p.title if p else "")
        self.teacher_var: tk.StringVar = tk.StringVar(value=p.teacher if p else "")
        self.deadline_var: tk.StringVar = tk.StringVar(value=p.deadline if p else "")
        self.capacity_var: tk.StringVar = tk.StringVar(value=str(p.capacity) if p else "0")
        self.status_var: tk.StringVar = tk.StringVar(value=p.status if p else "进行中")

        self._add_row("项目名称 *：", ttk.Entry(self._body, textvariable=self.title_var))
        self._add_row("指导教师 *：", ttk.Entry(self._body, textvariable=self.teacher_var))
        self._add_row("截止日期（YYYY-MM-DD）：", ttk.Entry(self._body, textvariable=self.deadline_var))
        self._add_row("名额（0 表示不限）：", ttk.Entry(self._body, textvariable=self.capacity_var))
        self._add_row(
            "项目状态：",
            ttk.Combobox(
                self._body,
                textvariable=self.status_var,
                values=list(PROJECT_STATUS_CHOICES),
                state="readonly",
            ),
        )
        description_text: tk.Text = tk.Text(
            self._body, height=4, width=32, wrap="word", relief="solid", borderwidth=1
        )
        if p and p.description:
            description_text.insert("1.0", p.description)
        self.description_text: tk.Text = description_text
        self._add_row("项目简介：", description_text, pady=4, label_sticky="ne")

    def _submit(self) -> None:
        title: str = normalize_text(self.title_var.get())
        teacher: str = normalize_text(self.teacher_var.get())
        deadline: str = normalize_text(self.deadline_var.get())
        capacity_text: str = normalize_text(self.capacity_var.get()) or "0"
        if not is_valid_name(title):
            messagebox.showwarning("输入有误", "项目名称不能为空。", parent=self)
            return
        if not is_valid_name(teacher):
            messagebox.showwarning("输入有误", "指导教师不能为空。", parent=self)
            return
        if not is_valid_date(deadline):
            messagebox.showwarning(
                "输入有误",
                "截止日期格式应为 YYYY-MM-DD（例如 2026-12-31），也可留空表示无期限。",
                parent=self,
            )
            return
        if not is_valid_capacity(capacity_text):
            messagebox.showwarning("输入有误", "名额必须是非负整数，0 表示不限名额。", parent=self)
            return
        status: str = normalize_text(self.status_var.get()) or "进行中"
        project: Project = Project(
            project_id=self.project.project_id if self.project is not None else 0,
            title=title,
            description=self.description_text.get("1.0", "end-1c").strip(),
            teacher=teacher,
            deadline=deadline,
            capacity=int(capacity_text),
            status=status,
        )
        if self._editing:
            ok: bool = project_service.update_project(self.conn, project)
            fail_text: str = "修改失败：名额不能小于已选人数，或项目已不存在。"
        else:
            ok = project_service.add_project(self.conn, project)
            fail_text = "新增失败：请检查项目名称、指导教师、名额与状态是否合法。"
        if not ok:
            messagebox.showwarning("保存失败", fail_text, parent=self)
            return
        self.result = project
        self.destroy()


class ChoiceDialog(_FormDialog):
    """通用单选对话框：从给定选项中选出一个值。"""

    def __init__(
        self,
        parent: tk.Misc,
        title: str,
        label: str,
        choices: tuple[str, ...],
        initial: str = "",
        hint: str = "",
    ) -> None:
        self._label: str = label
        self._choices: tuple[str, ...] = tuple(choices)
        self._initial: str = (
            initial if initial in self._choices else (self._choices[0] if self._choices else "")
        )
        self._hint: str = hint
        super().__init__(parent, title, width=400, height=225, ok_text="确定")

    def _build_fields(self) -> None:
        self.value_var: tk.StringVar = tk.StringVar(value=self._initial)
        self._add_row(
            self._label,
            ttk.Combobox(
                self._body,
                textvariable=self.value_var,
                values=list(self._choices),
                state="readonly",
                width=24,
            ),
        )
        if self._hint:
            ttk.Label(
                self._body,
                text=self._hint,
                foreground=COLOR_MUTED,
                wraplength=330,
            ).grid(row=self._row, column=0, columnspan=2, sticky="w", pady=(8, 0))
            self._row += 1

    def _submit(self) -> None:
        value: str = normalize_text(self.value_var.get())
        if value not in self._choices:
            messagebox.showwarning("输入有误", "请选择有效的选项。", parent=self)
            return
        self.result = value
        self.destroy()


class EnrollDialog(_FormDialog):
    """学生选题（加入项目）对话框。"""

    def __init__(
        self,
        parent: tk.Misc,
        conn: sqlite3.Connection,
        project: Project,
        students: list[Student],
    ) -> None:
        self.conn: sqlite3.Connection = conn
        self.project: Project = project
        self._student_map: dict[str, str] = {
            _student_display(s): s.student_id for s in students
        }
        super().__init__(parent, "学生选题（加入项目）", width=470, height=275, ok_text="加入")

    def _build_fields(self) -> None:
        displays: list[str] = list(self._student_map.keys())
        self.student_var: tk.StringVar = tk.StringVar(value=displays[0] if displays else "")
        self.role_var: tk.StringVar = tk.StringVar(value="组员")
        self._add_row("项目：", ttk.Label(self._body, text=_project_display(self.project)))
        self._add_row(
            "学生 *：",
            ttk.Combobox(
                self._body,
                textvariable=self.student_var,
                values=displays,
                state="readonly",
            ),
        )
        self._add_row(
            "组内角色：",
            ttk.Combobox(
                self._body,
                textvariable=self.role_var,
                values=list(ROLE_CHOICES),
                state="readonly",
            ),
        )

    def _submit(self) -> None:
        student_id: str | None = self._student_map.get(normalize_text(self.student_var.get()))
        if not student_id:
            messagebox.showwarning("输入有误", "请选择要加入项目的学生。", parent=self)
            return
        role: str = normalize_text(self.role_var.get())
        if not project_service.join_project(self.conn, self.project.project_id, student_id, role):
            messagebox.showwarning(
                "加入失败",
                "加入失败：该学生可能已选过此项目，或项目名额已满。",
                parent=self,
            )
            return
        self.result = student_id
        self.destroy()


class RoleDialog(_FormDialog):
    """修改组内角色对话框。"""

    def __init__(
        self,
        parent: tk.Misc,
        conn: sqlite3.Connection,
        project_id: int,
        student: Student,
        current_role: str,
    ) -> None:
        self.conn: sqlite3.Connection = conn
        self.project_id: int = project_id
        self.student: Student = student
        self.current_role: str = current_role
        super().__init__(parent, "修改组内角色", width=400, height=220, ok_text="保存")

    def _build_fields(self) -> None:
        self.role_var: tk.StringVar = tk.StringVar(value=self.current_role)
        self._add_row("学生：", ttk.Label(self._body, text=_student_display(self.student)))
        self._add_row(
            "组内角色：",
            ttk.Combobox(
                self._body,
                textvariable=self.role_var,
                values=list(ROLE_CHOICES),
                state="readonly",
            ),
        )

    def _submit(self) -> None:
        role: str = normalize_text(self.role_var.get())
        if not project_service.update_member_role(
            self.conn, self.project_id, self.student.student_id, role
        ):
            messagebox.showwarning(
                "保存失败", "修改角色失败：该学生可能已不在该项目中。", parent=self
            )
            return
        self.result = role
        self.destroy()


class GradeDialog(_FormDialog):
    """录入 / 修改成绩对话框。"""

    def __init__(
        self, parent: tk.Misc, conn: sqlite3.Connection, grade: Grade | None = None
    ) -> None:
        self.conn: sqlite3.Connection = conn
        self.grade: Grade | None = grade
        self._editing: bool = grade is not None
        projects: list[Project] = project_service.search_projects(conn)
        self._project_map: dict[str, Project] = {
            _project_display(p): p for p in projects
        }
        self._student_map: dict[str, str] = {}
        super().__init__(
            parent,
            "修改成绩" if self._editing else "录入成绩",
            width=480,
            height=330,
        )

    def _initial_project_display(self) -> str:
        """编辑已有成绩时定位其所属项目的显示文本；新增时取第一个项目。"""
        if self.grade is not None:
            for display, project in self._project_map.items():
                if project.project_id == self.grade.project_id:
                    return display
        return next(iter(self._project_map), "")

    def _build_fields(self) -> None:
        self.project_var: tk.StringVar = tk.StringVar(value=self._initial_project_display())
        self.student_var: tk.StringVar = tk.StringVar()
        score_value: str = f"{self.grade.score:g}" if self.grade is not None else ""
        self.score_var: tk.StringVar = tk.StringVar(value=score_value)
        self.comment_var: tk.StringVar = tk.StringVar(
            value=self.grade.comment if self.grade is not None else ""
        )

        self.project_combo: ttk.Combobox = ttk.Combobox(
            self._body,
            textvariable=self.project_var,
            values=list(self._project_map.keys()),
            state="readonly",
        )
        if self._editing:
            # 项目 + 学生是成绩的联合主键，修改成绩时只允许改分数与评语
            self.project_combo.configure(state="disabled")
        self._add_row("项目 *：", self.project_combo)

        self.student_combo: ttk.Combobox = ttk.Combobox(
            self._body,
            textvariable=self.student_var,
            state="readonly",
        )
        if self._editing:
            self.student_combo.configure(state="disabled")
        else:
            self.student_combo.bind(
                "<<ComboboxSelected>>", lambda _event: None
            )
            self.project_combo.bind(
                "<<ComboboxSelected>>", lambda _event: self._load_students()
            )
        self._add_row("学生 *：", self.student_combo)
        self._add_row("分数（0~100）*：", ttk.Entry(self._body, textvariable=self.score_var))
        self._add_row("评语：", ttk.Entry(self._body, textvariable=self.comment_var))
        self._load_students()

    def _load_students(self, keep_display: str = "") -> None:
        """根据当前所选项目刷新学生下拉框（只列出该项目成员）。"""
        project: Project | None = self._project_map.get(normalize_text(self.project_var.get()))
        self._student_map = {}
        if project is None:
            self.student_combo.configure(values=[])
            self.student_var.set("")
            return
        members: list[tuple[Student, str]] = project_service.list_project_members(
            self.conn, project.project_id
        )
        displays: list[str] = []
        for student, _role in members:
            display: str = _student_display(student)
            self._student_map[display] = student.student_id
            displays.append(display)
        if self._editing and self.grade is not None:
            student = student_service.get_student(self.conn, self.grade.student_id)
            if student is not None:
                display = _student_display(student)
                if display not in self._student_map:
                    self._student_map[display] = student.student_id
                    displays.append(display)
                keep_display = display
        self.student_combo.configure(values=displays)
        if keep_display and keep_display in displays:
            self.student_var.set(keep_display)
        elif displays:
            self.student_var.set(displays[0])
        else:
            self.student_var.set("")

    def _submit(self) -> None:
        project: Project | None = self._project_map.get(normalize_text(self.project_var.get()))
        if project is None:
            messagebox.showwarning("输入有误", "请选择项目。", parent=self)
            return
        student_id: str | None = self._student_map.get(normalize_text(self.student_var.get()))
        if not student_id:
            messagebox.showwarning(
                "输入有误",
                "请选择学生；若下拉列表为空，请先在「选题管理」中把学生加入该项目。",
                parent=self,
            )
            return
        score_text: str = normalize_text(self.score_var.get())
        if not is_valid_score(score_text):
            messagebox.showwarning("输入有误", "分数必须是 0~100 之间的数字。", parent=self)
            return
        grade: Grade = Grade(
            project_id=project.project_id,
            student_id=student_id,
            score=float(score_text),
            comment=normalize_text(self.comment_var.get()),
        )
        if self._editing:
            ok: bool = grade_service.update_grade(self.conn, grade)
            fail_text: str = "修改失败：成绩记录可能已不存在。"
        else:
            ok = grade_service.add_grade(self.conn, grade)
            fail_text = "录入失败：该学生可能未参与所选项目，或该成绩已存在。"
        if not ok:
            messagebox.showwarning("保存失败", fail_text, parent=self)
            return
        self.result = grade
        self.destroy()


class TaskDialog(_FormDialog):
    """新增 / 修改任务对话框。"""

    def __init__(
        self, parent: tk.Misc, conn: sqlite3.Connection, task: Task | None = None
    ) -> None:
        self.conn: sqlite3.Connection = conn
        self.task: Task | None = task
        self._editing: bool = task is not None
        projects: list[Project] = project_service.search_projects(conn)
        self._project_map: dict[str, Project] = {
            _project_display(p): p for p in projects
        }
        students: list[Student] = student_service.list_students(conn)
        self._assignee_map: dict[str, str] = {"（未分配）": ""}
        for student in students:
            self._assignee_map[_student_display(student)] = student.student_id
        super().__init__(
            parent,
            "修改任务" if self._editing else "新增任务",
            width=500,
            height=455,
        )

    def _initial_project_display(self) -> str:
        if self.task is not None:
            for display, project in self._project_map.items():
                if project.project_id == self.task.project_id:
                    return display
        return next(iter(self._project_map), "")

    def _initial_assignee_display(self) -> str:
        if self.task is None or not self.task.assignee_id:
            return "（未分配）"
        for display, student_id in self._assignee_map.items():
            if student_id == self.task.assignee_id:
                return display
        # 负责人记录不在学生表中时仍原样显示学号，避免信息丢失
        self._assignee_map[self.task.assignee_id] = self.task.assignee_id
        return self.task.assignee_id

    def _build_fields(self) -> None:
        t: Task | None = self.task
        self.project_var: tk.StringVar = tk.StringVar(value=self._initial_project_display())
        self.title_var: tk.StringVar = tk.StringVar(value=t.title if t else "")
        self.assignee_var: tk.StringVar = tk.StringVar(value=self._initial_assignee_display())
        self.deadline_var: tk.StringVar = tk.StringVar(value=t.deadline if t else "")
        self.status_var: tk.StringVar = tk.StringVar(value=t.status if t else "未开始")

        self.project_combo: ttk.Combobox = ttk.Combobox(
            self._body,
            textvariable=self.project_var,
            values=list(self._project_map.keys()),
            state="readonly",
        )
        if self._editing:
            # 任务所属项目不可在修改任务时变更，避免任务被误挂到其他项目
            self.project_combo.configure(state="disabled")
        self._add_row("所属项目 *：", self.project_combo)
        self._add_row("任务名称 *：", ttk.Entry(self._body, textvariable=self.title_var))
        self._add_row(
            "负责人：",
            ttk.Combobox(
                self._body,
                textvariable=self.assignee_var,
                values=list(self._assignee_map.keys()),
                state="readonly",
            ),
        )
        self._add_row(
            "截止日期（YYYY-MM-DD）：",
            ttk.Entry(self._body, textvariable=self.deadline_var),
        )
        status_combo: ttk.Combobox = ttk.Combobox(
            self._body,
            textvariable=self.status_var,
            values=list(TASK_STATUS_CHOICES),
            state="readonly",
        )
        if self._editing:
            # 状态需按流转规则修改，请使用列表上方的「流转状态」按钮
            status_combo.configure(state="disabled")
        self._add_row("状态：", status_combo)
        description_text: tk.Text = tk.Text(
            self._body, height=3, width=32, wrap="word", relief="solid", borderwidth=1
        )
        if t and t.description:
            description_text.insert("1.0", t.description)
        self.description_text: tk.Text = description_text
        self._add_row("任务详情：", description_text, pady=4, label_sticky="ne")

    def _submit(self) -> None:
        project: Project | None = self._project_map.get(normalize_text(self.project_var.get()))
        if project is None:
            messagebox.showwarning("输入有误", "请选择所属项目；若暂无项目，请先创建项目。", parent=self)
            return
        title: str = normalize_text(self.title_var.get())
        if not title:
            messagebox.showwarning("输入有误", "任务名称不能为空。", parent=self)
            return
        deadline: str = normalize_text(self.deadline_var.get())
        if not is_valid_date(deadline):
            messagebox.showwarning(
                "输入有误",
                "截止日期格式应为 YYYY-MM-DD（例如 2026-12-31），也可留空表示无期限。",
                parent=self,
            )
            return
        assignee_id: str = self._assignee_map.get(normalize_text(self.assignee_var.get()), "")
        status: str = normalize_text(self.status_var.get()) or "未开始"
        task: Task = Task(
            task_id=self.task.task_id if self.task is not None else 0,
            project_id=project.project_id,
            title=title,
            description=self.description_text.get("1.0", "end-1c").strip(),
            assignee_id=assignee_id,
            deadline=deadline,
            status=status,
        )
        if self._editing:
            ok: bool = task_service.update_task(self.conn, task)
            fail_text: str = "修改失败：任务可能已不存在，或负责人/日期不合法。"
        else:
            ok = task_service.add_task(self.conn, task)
            fail_text = "新增失败：请检查项目是否存在、负责人是否存在、日期格式是否正确。"
        if not ok:
            messagebox.showwarning("保存失败", fail_text, parent=self)
            return
        self.result = task
        self.destroy()


class TableDialog(tk.Toplevel):
    """只读表格弹窗，用于展示未录成绩成员、逾期任务等辅助查询结果。"""

    def __init__(
        self,
        parent: tk.Misc,
        title: str,
        columns: tuple[ColumnSpec, ...],
        rows: list[tuple[object, ...]],
        summary: str = "",
    ) -> None:
        super().__init__(parent)
        self.withdraw()
        self.title(title)
        body: ttk.Frame = ttk.Frame(self, padding=16)
        body.pack(fill="both", expand=True)
        if summary:
            ttk.Label(body, text=summary, foreground="#334155").pack(anchor="w", pady=(0, 10))
        tree_frame: ttk.Frame = ttk.Frame(body)
        tree_frame.pack(fill="both", expand=True)
        tree: ttk.Treeview = _create_tree(tree_frame, columns, height=12)
        for row in rows:
            tree.insert("", "end", values=tuple(str(value) for value in row))
        footer: ttk.Frame = ttk.Frame(body)
        footer.pack(fill="x", pady=(12, 0))
        ttk.Button(footer, text="关闭", command=self.destroy).pack(side="right")
        self.bind("<Escape>", lambda _event: self.destroy())
        self.update_idletasks()
        _center_window(self, parent, 640, 420)
        self.deiconify()
        self.transient(parent.winfo_toplevel())
        self.grab_set()
        self.wait_window()


# ----------------------------------------------------------------------
# 功能页面
# ----------------------------------------------------------------------
class _Page(ttk.Frame):
    """功能页面基类：统一持有应用引用与数据库连接。"""

    def __init__(self, master: tk.Misc, app: "App") -> None:
        super().__init__(master, padding=(22, 16))
        self.app: "App" = app
        self.conn: sqlite3.Connection = app.conn
        self._build()

    def _build(self) -> None:
        raise NotImplementedError

    def refresh(self) -> None:
        raise NotImplementedError


class StudentsPage(_Page):
    """学生信息管理页：筛选、新增、修改、删除。"""

    def _build(self) -> None:
        _add_page_header(self, "学生信息管理", "支持按学号或姓名筛选；双击行可修改。")
        filter_bar: ttk.Frame = ttk.Frame(self)
        filter_bar.pack(fill="x", pady=(0, 8))
        ttk.Label(filter_bar, text="关键字：").pack(side="left")
        self.keyword_var: tk.StringVar = tk.StringVar()
        keyword_entry: ttk.Entry = ttk.Entry(filter_bar, textvariable=self.keyword_var, width=22)
        keyword_entry.pack(side="left", padx=(0, 8))
        keyword_entry.bind("<Return>", lambda _event: self.refresh())
        ttk.Button(filter_bar, text="查询", command=self.refresh).pack(side="left")
        ttk.Button(filter_bar, text="重置", command=self._reset).pack(side="left", padx=(6, 0))

        # 操作按钮单独一行：放在筛选栏外，窗口缩到最小尺寸时也不会被挤掉
        action_bar: ttk.Frame = ttk.Frame(self)
        action_bar.pack(fill="x", pady=(0, 10))
        ttk.Button(action_bar, text="新增学生", command=self._add).pack(side="left", padx=(0, 3))
        ttk.Button(action_bar, text="修改", command=self._edit).pack(side="left", padx=3)
        self.delete_button: ttk.Button = ttk.Button(
            action_bar, text="删除", command=self._delete
        )
        self.delete_button.pack(side="left", padx=3)
        ttk.Button(action_bar, text="刷新", command=self.refresh).pack(side="right")

        self.hint_var: tk.StringVar = tk.StringVar(value="")
        ttk.Label(self, textvariable=self.hint_var, foreground=COLOR_MUTED).pack(
            side="bottom", anchor="w", pady=(8, 0)
        )
        tree_frame: ttk.Frame = ttk.Frame(self)
        tree_frame.pack(fill="both", expand=True)
        self.tree: ttk.Treeview = _create_tree(
            tree_frame,
            (
                ("student_id", "学号", 120),
                ("name", "姓名", 100),
                ("class_name", "班级", 120),
                ("email", "邮箱", 220),
                ("phone", "联系电话", 140),
            ),
        )
        self.tree.bind("<Double-1>", lambda _event: self._edit(silent=True))

    def refresh(self) -> None:
        keyword: str = normalize_text(self.keyword_var.get()).lower()
        students: list[Student] = student_service.list_students(self.conn)
        if keyword:
            students = [
                s
                for s in students
                if keyword in s.student_id.lower() or keyword in s.name.lower()
            ]
        self.tree.delete(*self.tree.get_children())
        for student in students:
            self.tree.insert(
                "",
                "end",
                iid=student.student_id,
                values=(
                    student.student_id,
                    student.name,
                    student.class_name or "-",
                    student.email or "-",
                    student.phone or "-",
                ),
            )
        if students:
            self.hint_var.set(f"共 {len(students)} 条记录；双击行可修改。")
            self.app.set_status(f"学生列表已刷新，共 {len(students)} 条记录。")
        elif keyword:
            self.hint_var.set("未找到匹配的学生，请调整关键字后重试。")
            self.app.set_status("未找到匹配的学生。")
        else:
            self.hint_var.set("暂无学生记录，点击「新增学生」添加第一条记录。")
            self.app.set_status("暂无学生记录。")

    def _reset(self) -> None:
        self.keyword_var.set("")
        self.refresh()

    def _add(self) -> None:
        student: Student | None = StudentDialog(self, self.conn).show()
        if student is not None:
            self.refresh()
            self.app.set_status(f"已新增学生：{student.student_id} {student.name}。", "success")

    def _edit(self, silent: bool = False) -> None:
        selection: tuple[str, ...] = self.tree.selection()
        if not selection:
            if not silent:
                messagebox.showinfo("提示", "请先在列表中选择一条记录。", parent=self)
            return
        student: Student | None = student_service.get_student(self.conn, selection[0])
        if student is None:
            messagebox.showwarning("提示", "该学生记录已不存在，列表将刷新。", parent=self)
            self.refresh()
            return
        updated: Student | None = StudentDialog(self, self.conn, student).show()
        if updated is not None:
            self.refresh()
            self.app.set_status(f"已修改学生：{updated.student_id} {updated.name}。", "success")

    def _delete(self) -> None:
        selection: tuple[str, ...] = self.tree.selection()
        if not selection:
            messagebox.showinfo("提示", "请先在列表中选择一条记录。", parent=self)
            return
        student_id: str = selection[0]
        if not messagebox.askyesno(
            "删除确认",
            f"确定删除学号 {student_id} 的学生吗？\n该学生的选题记录与成绩将一并删除，且无法恢复。",
            parent=self,
        ):
            return
        if student_service.delete_student(self.conn, student_id):
            self.refresh()
            self.app.set_status(f"已删除学生：{student_id}。", "success")
        else:
            messagebox.showwarning("删除失败", "删除失败：学生可能已被删除。", parent=self)


class ProjectsPage(_Page):
    """项目信息管理页：筛选、增删改、修改状态。"""

    def _build(self) -> None:
        _add_page_header(self, "项目信息管理", "支持按项目名称与指导教师筛选；双击行可修改。")
        self._projects: dict[str, Project] = {}

        filter_bar: ttk.Frame = ttk.Frame(self)
        filter_bar.pack(fill="x", pady=(0, 8))
        ttk.Label(filter_bar, text="项目名称：").pack(side="left")
        self.title_var: tk.StringVar = tk.StringVar()
        title_entry: ttk.Entry = ttk.Entry(filter_bar, textvariable=self.title_var, width=20)
        title_entry.pack(side="left", padx=(0, 10))
        title_entry.bind("<Return>", lambda _event: self.refresh())
        ttk.Label(filter_bar, text="指导教师：").pack(side="left")
        self.teacher_var: tk.StringVar = tk.StringVar()
        teacher_entry: ttk.Entry = ttk.Entry(filter_bar, textvariable=self.teacher_var, width=16)
        teacher_entry.pack(side="left", padx=(0, 10))
        teacher_entry.bind("<Return>", lambda _event: self.refresh())
        ttk.Button(filter_bar, text="查询", command=self.refresh).pack(side="left")
        ttk.Button(filter_bar, text="重置", command=self._reset).pack(side="left", padx=(6, 0))

        action_bar: ttk.Frame = ttk.Frame(self)
        action_bar.pack(fill="x", pady=(0, 10))
        ttk.Button(action_bar, text="新增项目", command=self._add).pack(side="left", padx=(0, 3))
        ttk.Button(action_bar, text="修改项目", command=self._edit).pack(side="left", padx=3)
        ttk.Button(action_bar, text="修改状态", command=self._change_status).pack(side="left", padx=3)
        ttk.Button(action_bar, text="删除项目", command=self._delete).pack(side="left", padx=3)
        ttk.Button(action_bar, text="刷新", command=self.refresh).pack(side="right")

        self.hint_var: tk.StringVar = tk.StringVar(value="")
        ttk.Label(self, textvariable=self.hint_var, foreground=COLOR_MUTED).pack(
            side="bottom", anchor="w", pady=(8, 0)
        )
        tree_frame: ttk.Frame = ttk.Frame(self)
        tree_frame.pack(fill="both", expand=True)
        self.tree: ttk.Treeview = _create_tree(
            tree_frame,
            (
                ("project_id", "编号", 70),
                ("title", "项目名称", 220),
                ("teacher", "指导教师", 110),
                ("deadline", "截止日期", 110),
                ("capacity", "名额", 80),
                ("member_count", "已选人数", 90),
                ("status", "状态", 90),
            ),
        )
        self.tree.bind("<Double-1>", lambda _event: self._edit(silent=True))

    def refresh(self) -> None:
        projects: list[Project] = project_service.search_projects(
            self.conn, self.title_var.get(), self.teacher_var.get()
        )
        self._projects = {str(p.project_id): p for p in projects}
        self.tree.delete(*self.tree.get_children())
        for project in projects:
            member_count: int = project_service.count_members(self.conn, project.project_id)
            capacity: str = "不限" if project.is_unlimited else str(project.capacity)
            self.tree.insert(
                "",
                "end",
                iid=str(project.project_id),
                values=(
                    project.project_id,
                    project.title,
                    project.teacher or "-",
                    project.deadline or "-",
                    capacity,
                    member_count,
                    project.status,
                ),
            )
        if projects:
            self.hint_var.set(f"共 {len(projects)} 个项目；双击行可修改。")
            self.app.set_status(f"项目列表已刷新，共 {len(projects)} 个项目。")
        elif normalize_text(self.title_var.get()) or normalize_text(self.teacher_var.get()):
            self.hint_var.set("未找到符合条件的项目，请调整筛选条件后重试。")
            self.app.set_status("未找到符合条件的项目。")
        else:
            self.hint_var.set("暂无项目记录，点击「新增项目」添加第一条记录。")
            self.app.set_status("暂无项目记录。")

    def _reset(self) -> None:
        self.title_var.set("")
        self.teacher_var.set("")
        self.refresh()

    def _add(self) -> None:
        project: Project | None = ProjectDialog(self, self.conn).show()
        if project is not None:
            self.refresh()
            self.app.set_status(f"已新增项目：{project.title}。", "success")

    def _edit(self, silent: bool = False) -> None:
        selection: tuple[str, ...] = self.tree.selection()
        if not selection:
            if not silent:
                messagebox.showinfo("提示", "请先在列表中选择一条记录。", parent=self)
            return
        project: Project | None = self._projects.get(selection[0])
        if project is None:
            self.refresh()
            return
        updated: Project | None = ProjectDialog(self, self.conn, project).show()
        if updated is not None:
            self.refresh()
            self.app.set_status(f"已修改项目：{updated.title}。", "success")

    def _change_status(self) -> None:
        selection: tuple[str, ...] = self.tree.selection()
        if not selection:
            messagebox.showinfo("提示", "请先在列表中选择一条记录。", parent=self)
            return
        project: Project | None = self._projects.get(selection[0])
        if project is None:
            self.refresh()
            return
        new_status: str | None = ChoiceDialog(
            self,
            "修改项目状态",
            "项目状态：",
            PROJECT_STATUS_CHOICES,
            initial=project.status,
            hint=f"项目：{project.title}",
        ).show()
        if new_status is None:
            return
        if new_status == project.status:
            self.app.set_status("项目状态未变化。")
            return
        if project_service.set_project_status(self.conn, project.project_id, new_status):
            self.refresh()
            self.app.set_status(f"项目「{project.title}」状态已改为「{new_status}」。", "success")
        else:
            messagebox.showwarning("修改失败", "状态修改失败：项目可能已被删除。", parent=self)

    def _delete(self) -> None:
        selection: tuple[str, ...] = self.tree.selection()
        if not selection:
            messagebox.showinfo("提示", "请先在列表中选择一条记录。", parent=self)
            return
        project: Project | None = self._projects.get(selection[0])
        title: str = project.title if project is not None else selection[0]
        if not messagebox.askyesno(
            "删除确认",
            f"确定删除项目「{title}」吗？\n该项目的选题记录、任务与成绩将一并删除，且无法恢复。",
            parent=self,
        ):
            return
        if project_service.delete_project(self.conn, int(selection[0])):
            self.refresh()
            self.app.set_status(f"已删除项目：{title}。", "success")
        else:
            messagebox.showwarning("删除失败", "删除失败：项目可能已被删除。", parent=self)


class EnrollPage(_Page):
    """学生选题管理页：加入项目、修改组内角色、查看项目成员。"""

    def _build(self) -> None:
        _add_page_header(self, "学生选题管理", "先选择项目，再管理该项目的成员与组内角色。")
        self._project_map: dict[str, Project] = {}

        toolbar: ttk.Frame = ttk.Frame(self)
        toolbar.pack(fill="x", pady=(0, 8))
        ttk.Label(toolbar, text="项目：").pack(side="left")
        self.project_var: tk.StringVar = tk.StringVar()
        self.project_combo: ttk.Combobox = ttk.Combobox(
            toolbar, textvariable=self.project_var, state="readonly", width=36
        )
        self.project_combo.pack(side="left", padx=(0, 8))
        self.project_combo.bind("<<ComboboxSelected>>", lambda _event: self._on_project_change())
        ttk.Button(toolbar, text="加入成员", command=self._add_member).pack(side="left", padx=3)
        ttk.Button(toolbar, text="修改角色", command=self._change_role).pack(side="left", padx=3)
        ttk.Button(toolbar, text="刷新", command=self.refresh).pack(side="right")

        self.info_var: tk.StringVar = tk.StringVar(value="")
        ttk.Label(self, textvariable=self.info_var, foreground="#334155").pack(
            anchor="w", pady=(0, 8)
        )
        self.hint_var: tk.StringVar = tk.StringVar(value="")
        ttk.Label(self, textvariable=self.hint_var, foreground=COLOR_MUTED).pack(
            side="bottom", anchor="w", pady=(8, 0)
        )
        tree_frame: ttk.Frame = ttk.Frame(self)
        tree_frame.pack(fill="both", expand=True)
        self.tree: ttk.Treeview = _create_tree(
            tree_frame,
            (
                ("student_id", "学号", 130),
                ("name", "姓名", 110),
                ("class_name", "班级", 130),
                ("role", "组内角色", 100),
            ),
        )
        self.tree.bind("<Double-1>", lambda _event: self._change_role(silent=True))

    def refresh(self) -> None:
        projects: list[Project] = project_service.search_projects(self.conn)
        self._project_map = {_project_display(p): p for p in projects}
        displays: list[str] = list(self._project_map.keys())
        self.project_combo.configure(values=displays)
        if self.project_var.get() not in displays:
            self.project_var.set(displays[0] if displays else "")
        self._load_members()

    def _current_project(self) -> Project | None:
        return self._project_map.get(normalize_text(self.project_var.get()))

    def _on_project_change(self) -> None:
        self._load_members()

    def _load_members(self) -> None:
        project: Project | None = self._current_project()
        self.tree.delete(*self.tree.get_children())
        if project is None:
            self.info_var.set("请先创建项目并选择要管理的项目。")
            self.hint_var.set("暂无项目记录，请先到「项目管理」中新增项目。")
            self.app.set_status("暂无项目记录。")
            return
        members: list[tuple[Student, str]] = project_service.list_project_members(
            self.conn, project.project_id
        )
        for student, role in members:
            self.tree.insert(
                "",
                "end",
                iid=student.student_id,
                values=(student.student_id, student.name, student.class_name or "-", role),
            )
        capacity: str = "不限" if project.is_unlimited else str(project.capacity)
        self.info_var.set(
            f"项目：{project.title}　｜　指导教师：{project.teacher or '-'}　｜　"
            f"已选 {len(members)}/{capacity}　｜　状态：{project.status}"
        )
        if members:
            self.hint_var.set(f"共 {len(members)} 名成员；双击行可修改组内角色。")
            self.app.set_status(f"项目「{project.title}」共有 {len(members)} 名成员。")
        else:
            self.hint_var.set("该项目暂无成员，点击「加入成员」添加第一位成员。")
            self.app.set_status(f"项目「{project.title}」暂无成员。")

    def _add_member(self) -> None:
        project: Project | None = self._current_project()
        if project is None:
            messagebox.showinfo(
                "提示", "请先选择项目；若暂无项目，请先到「项目管理」中创建。", parent=self
            )
            return
        students: list[Student] = student_service.list_students(self.conn)
        if not students:
            messagebox.showinfo("提示", "暂无学生，请先到「学生管理」中新增学生。", parent=self)
            return
        student_id: str | None = EnrollDialog(self, self.conn, project, students).show()
        if student_id is not None:
            self.refresh()
            self.app.set_status(
                f"已将学号 {student_id} 的学生加入项目「{project.title}」。", "success"
            )

    def _change_role(self, silent: bool = False) -> None:
        selection: tuple[str, ...] = self.tree.selection()
        project: Project | None = self._current_project()
        if not selection:
            if not silent:
                messagebox.showinfo("提示", "请先在列表中选择一条成员记录。", parent=self)
            return
        if project is None:
            return
        student: Student | None = student_service.get_student(self.conn, selection[0])
        if student is None:
            messagebox.showwarning("提示", "该学生记录已不存在，列表将刷新。", parent=self)
            self.refresh()
            return
        current_role: str = self.tree.set(selection[0], "role")
        role: str | None = RoleDialog(
            self, self.conn, project.project_id, student, current_role
        ).show()
        if role is not None:
            self.refresh()
            self.app.set_status(
                f"已将 {student.student_id} {student.name} 的组内角色改为「{role}」。", "success"
            )


class GradesPage(_Page):
    """成绩管理页：按项目/学号查询、录入、修改、删除、查看未录成员。"""

    def _build(self) -> None:
        _add_page_header(self, "成绩管理", "分数范围 0~100；只有已参与项目的学生才能录入成绩。")
        self._project_map: dict[str, Project] = {}
        self._grade_map: dict[str, Grade] = {}

        filter_bar: ttk.Frame = ttk.Frame(self)
        filter_bar.pack(fill="x", pady=(0, 8))
        ttk.Label(filter_bar, text="项目：").pack(side="left")
        self.project_var: tk.StringVar = tk.StringVar(value="全部项目")
        self.project_combo: ttk.Combobox = ttk.Combobox(
            filter_bar, textvariable=self.project_var, state="readonly", width=28
        )
        self.project_combo.pack(side="left", padx=(0, 10))
        self.project_combo.bind("<<ComboboxSelected>>", lambda _event: self.refresh())
        ttk.Label(filter_bar, text="学号：").pack(side="left")
        self.student_var: tk.StringVar = tk.StringVar()
        student_entry: ttk.Entry = ttk.Entry(filter_bar, textvariable=self.student_var, width=14)
        student_entry.pack(side="left", padx=(0, 10))
        student_entry.bind("<Return>", lambda _event: self.refresh())
        ttk.Button(filter_bar, text="查询", command=self.refresh).pack(side="left")
        ttk.Button(filter_bar, text="重置", command=self._reset).pack(side="left", padx=(6, 0))

        action_bar: ttk.Frame = ttk.Frame(self)
        action_bar.pack(fill="x", pady=(0, 10))
        ttk.Button(action_bar, text="录入成绩", command=self._add).pack(side="left", padx=(0, 3))
        ttk.Button(action_bar, text="修改成绩", command=self._edit).pack(side="left", padx=3)
        ttk.Button(action_bar, text="删除成绩", command=self._delete).pack(side="left", padx=3)
        ttk.Button(action_bar, text="查看未录成绩成员", command=self._view_ungraded).pack(
            side="left", padx=3
        )
        ttk.Button(action_bar, text="刷新", command=self.refresh).pack(side="right")

        self.hint_var: tk.StringVar = tk.StringVar(value="")
        ttk.Label(self, textvariable=self.hint_var, foreground=COLOR_MUTED).pack(
            side="bottom", anchor="w", pady=(8, 0)
        )
        tree_frame: ttk.Frame = ttk.Frame(self)
        tree_frame.pack(fill="both", expand=True)
        self.tree: ttk.Treeview = _create_tree(
            tree_frame,
            (
                ("project_id", "项目编号", 80),
                ("project_title", "项目名称", 180),
                ("student_id", "学号", 110),
                ("name", "姓名", 90),
                ("score", "分数", 70),
                ("is_pass", "是否及格", 85),
                ("comment", "评语", 220),
            ),
        )
        self.tree.bind("<Double-1>", lambda _event: self._edit(silent=True))

    def refresh(self) -> None:
        projects: list[Project] = project_service.search_projects(self.conn)
        self._project_map = {_project_display(p): p for p in projects}
        displays: list[str] = ["全部项目", *self._project_map.keys()]
        self.project_combo.configure(values=displays)
        if self.project_var.get() not in displays:
            self.project_var.set("全部项目")
        selected_project: Project | None = self._project_map.get(normalize_text(self.project_var.get()))
        student_filter: str = normalize_text(self.student_var.get())
        grades: list[Grade] = grade_service.list_grades(
            self.conn,
            project_id=selected_project.project_id if selected_project is not None else None,
            student_id=student_filter,
        )
        student_map: dict[str, Student] = {s.student_id: s for s in student_service.list_students(self.conn)}
        project_map: dict[int, Project] = {p.project_id: p for p in projects}
        self._grade_map = {}
        self.tree.delete(*self.tree.get_children())
        for grade in grades:
            iid: str = f"{grade.project_id}|{grade.student_id}"
            self._grade_map[iid] = grade
            student: Student | None = student_map.get(grade.student_id)
            project: Project | None = project_map.get(grade.project_id)
            self.tree.insert(
                "",
                "end",
                iid=iid,
                values=(
                    grade.project_id,
                    project.title if project is not None else "-",
                    grade.student_id,
                    student.name if student is not None else "-",
                    f"{grade.score:.1f}",
                    "及格" if grade.is_pass else "不及格",
                    grade.comment or "-",
                ),
            )
        if grades:
            self.hint_var.set(f"共 {len(grades)} 条成绩记录；双击行可修改。")
            self.app.set_status(f"成绩列表已刷新，共 {len(grades)} 条记录。")
        else:
            self.hint_var.set("暂无符合条件的成绩记录，可点击「录入成绩」添加。")
            self.app.set_status("暂无成绩记录。")

    def _reset(self) -> None:
        self.project_var.set("全部项目")
        self.student_var.set("")
        self.refresh()

    def _add(self) -> None:
        if not project_service.search_projects(self.conn):
            messagebox.showinfo("提示", "暂无项目，请先创建项目并安排学生选题，再录入成绩。", parent=self)
            return
        grade: Grade | None = GradeDialog(self, self.conn).show()
        if grade is not None:
            self.refresh()
            self.app.set_status(f"已录入成绩：学号 {grade.student_id}，分数 {grade.score:g}。", "success")

    def _edit(self, silent: bool = False) -> None:
        selection: tuple[str, ...] = self.tree.selection()
        if not selection:
            if not silent:
                messagebox.showinfo("提示", "请先在列表中选择一条成绩记录。", parent=self)
            return
        grade: Grade | None = self._grade_map.get(selection[0])
        if grade is None:
            self.refresh()
            return
        updated: Grade | None = GradeDialog(self, self.conn, grade).show()
        if updated is not None:
            self.refresh()
            self.app.set_status(
                f"已修改成绩：学号 {updated.student_id}，分数 {updated.score:g}。", "success"
            )

    def _delete(self) -> None:
        selection: tuple[str, ...] = self.tree.selection()
        if not selection:
            messagebox.showinfo("提示", "请先在列表中选择一条成绩记录。", parent=self)
            return
        grade: Grade | None = self._grade_map.get(selection[0])
        if grade is None:
            self.refresh()
            return
        if not messagebox.askyesno(
            "删除确认",
            f"确定删除学号 {grade.student_id} 在项目 {grade.project_id} 的成绩吗？",
            parent=self,
        ):
            return
        if grade_service.delete_grade(self.conn, grade.project_id, grade.student_id):
            self.refresh()
            self.app.set_status(f"已删除成绩：学号 {grade.student_id}。", "success")
        else:
            messagebox.showwarning("删除失败", "删除失败：成绩记录可能已被删除。", parent=self)

    def _view_ungraded(self) -> None:
        project: Project | None = self._project_map.get(normalize_text(self.project_var.get()))
        if project is None:
            messagebox.showinfo(
                "提示", "请先在筛选栏选择一个具体项目，再查看未录成绩成员。", parent=self
            )
            return
        student_ids: list[str] = grade_service.list_ungraded_members(self.conn, project.project_id)
        if not student_ids:
            messagebox.showinfo("提示", "该项目所有成员均已录入成绩。", parent=self)
            return
        student_map: dict[str, Student] = {s.student_id: s for s in student_service.list_students(self.conn)}
        rows: list[tuple[object, ...]] = []
        for student_id in student_ids:
            student: Student | None = student_map.get(student_id)
            rows.append(
                (
                    student_id,
                    student.name if student is not None else "-",
                    student.class_name if student is not None and student.class_name else "-",
                )
            )
        TableDialog(
            self,
            "未录成绩成员",
            (("student_id", "学号", 130), ("name", "姓名", 110), ("class_name", "班级", 130)),
            rows,
            summary=f"项目「{project.title}」还有 {len(rows)} 名成员未录入成绩。",
        )


class TasksPage(_Page):
    """任务与进度管理页：任务增删改、状态流转、逾期查看。"""

    def _build(self) -> None:
        _add_page_header(self, "任务与进度管理", "任务状态在未开始 / 进行中 / 已完成之间按规则流转；逾期任务以红色标注。")
        self._project_map: dict[str, Project] = {}
        self._task_map: dict[str, Task] = {}

        filter_bar: ttk.Frame = ttk.Frame(self)
        filter_bar.pack(fill="x", pady=(0, 8))
        ttk.Label(filter_bar, text="项目：").pack(side="left")
        self.project_var: tk.StringVar = tk.StringVar(value="全部项目")
        self.project_combo: ttk.Combobox = ttk.Combobox(
            filter_bar, textvariable=self.project_var, state="readonly", width=26
        )
        self.project_combo.pack(side="left", padx=(0, 10))
        self.project_combo.bind("<<ComboboxSelected>>", lambda _event: self.refresh())
        ttk.Label(filter_bar, text="状态：").pack(side="left")
        self.status_var: tk.StringVar = tk.StringVar(value="全部状态")
        self.status_combo: ttk.Combobox = ttk.Combobox(
            filter_bar,
            textvariable=self.status_var,
            values=["全部状态", *TASK_STATUS_CHOICES],
            state="readonly",
            width=12,
        )
        self.status_combo.pack(side="left", padx=(0, 10))
        self.status_combo.bind("<<ComboboxSelected>>", lambda _event: self.refresh())
        ttk.Button(filter_bar, text="查询", command=self.refresh).pack(side="left")
        ttk.Button(filter_bar, text="重置", command=self._reset).pack(side="left", padx=(6, 0))

        action_bar: ttk.Frame = ttk.Frame(self)
        action_bar.pack(fill="x", pady=(0, 10))
        ttk.Button(action_bar, text="新增任务", command=self._add).pack(side="left", padx=(0, 3))
        ttk.Button(action_bar, text="修改任务", command=self._edit).pack(side="left", padx=3)
        ttk.Button(action_bar, text="流转状态", command=self._change_status).pack(side="left", padx=3)
        ttk.Button(action_bar, text="删除任务", command=self._delete).pack(side="left", padx=3)
        ttk.Button(action_bar, text="逾期任务", command=self._view_overdue).pack(side="left", padx=3)
        ttk.Button(action_bar, text="刷新", command=self.refresh).pack(side="right")

        self.hint_var: tk.StringVar = tk.StringVar(value="")
        ttk.Label(self, textvariable=self.hint_var, foreground=COLOR_MUTED).pack(
            side="bottom", anchor="w", pady=(8, 0)
        )
        tree_frame: ttk.Frame = ttk.Frame(self)
        tree_frame.pack(fill="both", expand=True)
        self.tree: ttk.Treeview = _create_tree(
            tree_frame,
            (
                ("task_id", "编号", 65),
                ("project_title", "所属项目", 190),
                ("title", "任务名称", 200),
                ("assignee", "负责人", 100),
                ("deadline", "截止日期", 105),
                ("status", "状态", 85),
                ("overdue", "逾期", 65),
            ),
        )
        self.tree.tag_configure("overdue", foreground="#b91c1c")
        self.tree.bind("<Double-1>", lambda _event: self._edit(silent=True))

    def refresh(self) -> None:
        projects: list[Project] = project_service.search_projects(self.conn)
        self._project_map = {_project_display(p): p for p in projects}
        displays: list[str] = ["全部项目", *self._project_map.keys()]
        self.project_combo.configure(values=displays)
        if self.project_var.get() not in displays:
            self.project_var.set("全部项目")
        selected_project: Project | None = self._project_map.get(normalize_text(self.project_var.get()))
        status_filter: str = normalize_text(self.status_var.get())
        if status_filter not in TASK_STATUS_CHOICES:
            status_filter = ""
        tasks: list[Task] = task_service.list_tasks(
            self.conn,
            project_id=selected_project.project_id if selected_project is not None else None,
            status=status_filter,
        )
        project_map: dict[int, Project] = {p.project_id: p for p in projects}
        student_map: dict[str, Student] = {s.student_id: s for s in student_service.list_students(self.conn)}
        self._task_map = {}
        self.tree.delete(*self.tree.get_children())
        overdue_count: int = 0
        for task in tasks:
            iid: str = str(task.task_id)
            self._task_map[iid] = task
            project: Project | None = project_map.get(task.project_id)
            owner: Student | None = student_map.get(task.assignee_id) if task.assignee_id else None
            overdue: bool = task.is_overdue()
            if overdue:
                overdue_count += 1
            values: tuple[object, ...] = (
                task.task_id,
                project.title if project is not None else "-",
                task.title,
                f"{owner.student_id} {owner.name}" if owner is not None else ("-" if not task.assignee_id else task.assignee_id),
                task.deadline or "-",
                task.status,
                "是" if overdue else "-",
            )
            self.tree.insert(
                "",
                "end",
                iid=iid,
                values=values,
                tags=("overdue",) if overdue else (),
            )
        if tasks:
            overdue_text: str = f"，其中 {overdue_count} 条逾期" if overdue_count else ""
            self.hint_var.set(f"共 {len(tasks)} 条任务{overdue_text}；双击行可修改。")
            self.app.set_status(f"任务列表已刷新，共 {len(tasks)} 条任务。")
        else:
            self.hint_var.set("暂无符合条件的任务，可点击「新增任务」添加。")
            self.app.set_status("暂无任务记录。")

    def _reset(self) -> None:
        self.project_var.set("全部项目")
        self.status_var.set("全部状态")
        self.refresh()

    def _add(self) -> None:
        if not project_service.search_projects(self.conn):
            messagebox.showinfo("提示", "暂无项目，请先到「项目管理」中新增项目，再创建任务。", parent=self)
            return
        task: Task | None = TaskDialog(self, self.conn).show()
        if task is not None:
            self.refresh()
            self.app.set_status(f"已新增任务：{task.title}。", "success")

    def _edit(self, silent: bool = False) -> None:
        selection: tuple[str, ...] = self.tree.selection()
        if not selection:
            if not silent:
                messagebox.showinfo("提示", "请先在列表中选择一条任务记录。", parent=self)
            return
        task: Task | None = self._task_map.get(selection[0])
        if task is None:
            self.refresh()
            return
        updated: Task | None = TaskDialog(self, self.conn, task).show()
        if updated is not None:
            self.refresh()
            self.app.set_status(f"已修改任务：{updated.title}。", "success")

    def _change_status(self) -> None:
        selection: tuple[str, ...] = self.tree.selection()
        if not selection:
            messagebox.showinfo("提示", "请先在列表中选择一条任务记录。", parent=self)
            return
        task: Task | None = self._task_map.get(selection[0])
        if task is None:
            self.refresh()
            return
        allowed: tuple[str, ...] = TASK_STATUS_TRANSITIONS.get(task.status, ())
        if not allowed:
            messagebox.showinfo("提示", "当前状态没有可流转的目标状态。", parent=self)
            return
        new_status: str | None = ChoiceDialog(
            self,
            "流转任务状态",
            "目标状态：",
            allowed,
            hint=f"任务：{task.title}\n当前状态：{task.status}；允许流转到：{'、'.join(allowed)}",
        ).show()
        if new_status is None:
            return
        if task_service.set_task_status(self.conn, task.task_id, new_status):
            self.refresh()
            self.app.set_status(f"任务「{task.title}」状态已改为「{new_status}」。", "success")
        else:
            messagebox.showwarning("修改失败", "状态流转失败：任务可能已被删除。", parent=self)

    def _delete(self) -> None:
        selection: tuple[str, ...] = self.tree.selection()
        if not selection:
            messagebox.showinfo("提示", "请先在列表中选择一条任务记录。", parent=self)
            return
        task: Task | None = self._task_map.get(selection[0])
        if task is None:
            self.refresh()
            return
        if not messagebox.askyesno(
            "删除确认", f"确定删除任务「{task.title}」吗？", parent=self
        ):
            return
        if task_service.delete_task(self.conn, task.task_id):
            self.refresh()
            self.app.set_status(f"已删除任务：{task.title}。", "success")
        else:
            messagebox.showwarning("删除失败", "删除失败：任务可能已被删除。", parent=self)

    def _view_overdue(self) -> None:
        overdue: list[Task] = task_service.list_overdue_tasks(self.conn)
        if not overdue:
            messagebox.showinfo("提示", "当前没有逾期任务（逾期 = 未完成且截止日期早于今天）。", parent=self)
            return
        project_map: dict[int, Project] = {p.project_id: p for p in project_service.search_projects(self.conn)}
        student_map: dict[str, Student] = {s.student_id: s for s in student_service.list_students(self.conn)}
        rows: list[tuple[object, ...]] = []
        for task in overdue:
            project: Project | None = project_map.get(task.project_id)
            owner: Student | None = student_map.get(task.assignee_id) if task.assignee_id else None
            rows.append(
                (
                    task.task_id,
                    project.title if project is not None else "-",
                    task.title,
                    f"{owner.student_id} {owner.name}" if owner is not None else "-",
                    task.deadline or "-",
                    task.status,
                )
            )
        TableDialog(
            self,
            "逾期任务",
            (
                ("task_id", "编号", 65),
                ("project_title", "所属项目", 180),
                ("title", "任务名称", 200),
                ("assignee", "负责人", 110),
                ("deadline", "截止日期", 105),
                ("status", "状态", 80),
            ),
            rows,
            summary=f"共有 {len(rows)} 条逾期任务（未完成且已过截止日期，参考日期 {date.today().isoformat()}）。",
        )


class StatsPage(_Page):
    """数据统计页：参与人数、班级统计、成绩排名/分布、项目状态与逾期任务。"""

    def _build(self) -> None:
        _add_page_header(self, "数据统计", "各项目参与人数、班级统计、成绩排名与分布、项目状态及逾期任务。")
        self._stats_project_map: dict[str, Project] = {}
        self.notebook: ttk.Notebook = ttk.Notebook(self)
        self.notebook.pack(fill="both", expand=True)
        self._build_member_tab()
        self._build_class_tab()
        self._build_ranking_tab()
        self._build_distribution_tab()
        self._build_status_tab()
        self._build_overdue_tab()

    def _new_tab(self, title: str) -> ttk.Frame:
        tab: ttk.Frame = ttk.Frame(self.notebook, padding=(12, 10))
        self.notebook.add(tab, text=title)
        return tab

    def _build_member_tab(self) -> None:
        tab: ttk.Frame = self._new_tab("项目参与人数")
        self.member_hint: tk.StringVar = tk.StringVar(value="")
        ttk.Label(tab, textvariable=self.member_hint, foreground=COLOR_MUTED).pack(
            anchor="w", pady=(0, 8)
        )
        tree_frame: ttk.Frame = ttk.Frame(tab)
        tree_frame.pack(fill="both", expand=True)
        self.member_tree: ttk.Treeview = _create_tree(
            tree_frame,
            (
                ("project_id", "项目编号", 90),
                ("title", "项目名称", 300),
                ("capacity", "名额", 90),
                ("member_count", "已选人数", 100),
            ),
        )

    def _build_class_tab(self) -> None:
        tab: ttk.Frame = self._new_tab("班级统计")
        self.class_hint: tk.StringVar = tk.StringVar(value="")
        ttk.Label(tab, textvariable=self.class_hint, foreground=COLOR_MUTED).pack(
            anchor="w", pady=(0, 8)
        )
        tree_frame: ttk.Frame = ttk.Frame(tab)
        tree_frame.pack(fill="both", expand=True)
        self.class_tree: ttk.Treeview = _create_tree(
            tree_frame,
            (
                ("class_name", "班级", 220),
                ("student_count", "学生人数", 120),
                ("avg_score", "平均成绩", 120),
            ),
        )

    def _build_ranking_tab(self) -> None:
        tab: ttk.Frame = self._new_tab("成绩排名")
        bar: ttk.Frame = ttk.Frame(tab)
        bar.pack(fill="x", pady=(0, 8))
        ttk.Label(bar, text="项目：").pack(side="left")
        self.rank_project_var: tk.StringVar = tk.StringVar(value="全部项目")
        self.rank_project_combo: ttk.Combobox = ttk.Combobox(
            bar, textvariable=self.rank_project_var, state="readonly", width=32
        )
        self.rank_project_combo.pack(side="left", padx=(0, 8))
        self.rank_project_combo.bind("<<ComboboxSelected>>", lambda _event: self._refresh_ranking())
        ttk.Button(bar, text="查询", command=self._refresh_ranking).pack(side="left")
        self.rank_hint: tk.StringVar = tk.StringVar(value="")
        ttk.Label(tab, textvariable=self.rank_hint, foreground=COLOR_MUTED).pack(
            anchor="w", pady=(0, 8)
        )
        tree_frame: ttk.Frame = ttk.Frame(tab)
        tree_frame.pack(fill="both", expand=True)
        self.rank_tree: ttk.Treeview = _create_tree(
            tree_frame,
            (
                ("rank", "名次", 80),
                ("student_id", "学号", 120),
                ("name", "姓名", 110),
                ("title", "项目名称", 260),
                ("score", "分数", 90),
            ),
        )

    def _build_distribution_tab(self) -> None:
        tab: ttk.Frame = self._new_tab("分数分布")
        bar: ttk.Frame = ttk.Frame(tab)
        bar.pack(fill="x", pady=(0, 8))
        ttk.Label(bar, text="项目：").pack(side="left")
        self.dist_project_var: tk.StringVar = tk.StringVar(value="全部项目")
        self.dist_project_combo: ttk.Combobox = ttk.Combobox(
            bar, textvariable=self.dist_project_var, state="readonly", width=32
        )
        self.dist_project_combo.pack(side="left", padx=(0, 8))
        self.dist_project_combo.bind(
            "<<ComboboxSelected>>", lambda _event: self._refresh_distribution()
        )
        ttk.Button(bar, text="查询", command=self._refresh_distribution).pack(side="left")
        self.dist_summary_var: tk.StringVar = tk.StringVar(value="")
        ttk.Label(tab, textvariable=self.dist_summary_var, foreground="#334155").pack(
            anchor="w", pady=(0, 8)
        )
        tree_frame: ttk.Frame = ttk.Frame(tab)
        tree_frame.pack(fill="both", expand=True)
        self.dist_tree: ttk.Treeview = _create_tree(
            tree_frame,
            (("bucket", "分数段", 200), ("count", "人数", 100)),
        )

    def _build_status_tab(self) -> None:
        tab: ttk.Frame = self._new_tab("项目状态")
        self.status_hint: tk.StringVar = tk.StringVar(value="")
        ttk.Label(tab, textvariable=self.status_hint, foreground=COLOR_MUTED).pack(
            anchor="w", pady=(0, 8)
        )
        tree_frame: ttk.Frame = ttk.Frame(tab)
        tree_frame.pack(fill="both", expand=True)
        self.status_tree: ttk.Treeview = _create_tree(
            tree_frame,
            (("status", "项目状态", 180), ("total", "项目数量", 120)),
        )

    def _build_overdue_tab(self) -> None:
        tab: ttk.Frame = self._new_tab("逾期任务")
        self.overdue_hint: tk.StringVar = tk.StringVar(value="")
        ttk.Label(tab, textvariable=self.overdue_hint, foreground=COLOR_MUTED).pack(
            anchor="w", pady=(0, 8)
        )
        tree_frame: ttk.Frame = ttk.Frame(tab)
        tree_frame.pack(fill="both", expand=True)
        self.overdue_tree: ttk.Treeview = _create_tree(
            tree_frame,
            (
                ("task_id", "编号", 65),
                ("project_title", "所属项目", 180),
                ("title", "任务名称", 220),
                ("assignee", "负责人", 110),
                ("deadline", "截止日期", 110),
                ("status", "状态", 85),
            ),
        )

    def refresh(self) -> None:
        self._refresh_project_combos()
        self._refresh_member_tab()
        self._refresh_class_tab()
        self._refresh_ranking()
        self._refresh_distribution()
        self._refresh_status_tab()
        self._refresh_overdue_tab()
        self.app.set_status("统计数据已刷新。")

    def _refresh_project_combos(self) -> None:
        projects: list[Project] = project_service.search_projects(self.conn)
        self._stats_project_map = {_project_display(p): p for p in projects}
        displays: list[str] = ["全部项目", *self._stats_project_map.keys()]
        for combo, var in (
            (self.rank_project_combo, self.rank_project_var),
            (self.dist_project_combo, self.dist_project_var),
        ):
            combo.configure(values=displays)
            if var.get() not in displays:
                var.set("全部项目")

    def _selected_stats_project_id(self, var: tk.StringVar) -> int | None:
        project: Project | None = self._stats_project_map.get(normalize_text(var.get()))
        return project.project_id if project is not None else None

    def _refresh_member_tab(self) -> None:
        stats = stats_service.count_students_per_project(self.conn)
        self.member_tree.delete(*self.member_tree.get_children())
        for item in stats:
            self.member_tree.insert(
                "",
                "end",
                values=(
                    item.project_id,
                    item.title,
                    "不限" if item.capacity <= 0 else item.capacity,
                    item.member_count,
                ),
            )
        self.member_hint.set(
            f"共 {len(stats)} 个项目；未有人选题的项目显示为 0 人。" if stats else "暂无项目数据。"
        )

    def _refresh_class_tab(self) -> None:
        stats = stats_service.class_statistics(self.conn)
        self.class_tree.delete(*self.class_tree.get_children())
        for item in stats:
            avg_text: str = "-" if item.avg_score is None else f"{item.avg_score:.2f}"
            self.class_tree.insert(
                "",
                "end",
                values=(item.class_name or "（未填班级）", item.student_count, avg_text),
            )
        self.class_hint.set(
            f"共 {len(stats)} 个班级；平均成绩按该班学生在各项目的成绩计算。" if stats else "暂无班级数据。"
        )

    def _refresh_ranking(self) -> None:
        project_id: int | None = self._selected_stats_project_id(self.rank_project_var)
        ranking = stats_service.grade_ranking(self.conn, project_id)
        self.rank_tree.delete(*self.rank_tree.get_children())
        for item in ranking:
            self.rank_tree.insert(
                "",
                "end",
                values=(item.rank, item.student_id, item.name, item.title, f"{item.score:.1f}"),
            )
        if ranking:
            self.rank_hint.set(f"共 {len(ranking)} 条成绩；同分并列排名（竞赛排名 1/2/2/4）。")
        else:
            self.rank_hint.set("暂无成绩数据。")

    def _refresh_distribution(self) -> None:
        project_id: int | None = self._selected_stats_project_id(self.dist_project_var)
        dist = stats_service.score_distribution(self.conn, project_id)
        self.dist_tree.delete(*self.dist_tree.get_children())
        if dist.count == 0:
            self.dist_summary_var.set("暂无成绩数据。")
            return
        self.dist_summary_var.set(
            f"成绩条数：{dist.count}　｜　平均分：{dist.avg_score:.2f}　｜　"
            f"最高分：{dist.max_score:.2f}　｜　最低分：{dist.min_score:.2f}"
        )
        for label, count in dist.buckets.items():
            self.dist_tree.insert("", "end", values=(label, count))

    def _refresh_status_tab(self) -> None:
        stats: list[tuple[str, int]] = project_service.count_projects_by_status(self.conn)
        self.status_tree.delete(*self.status_tree.get_children())
        for status, total in stats:
            self.status_tree.insert("", "end", values=(status, total))
        total_projects: int = sum(total for _, total in stats)
        self.status_hint.set(f"项目总数：{total_projects}。" if total_projects else "暂无项目记录。")

    def _refresh_overdue_tab(self) -> None:
        tasks: list[Task] = task_service.list_overdue_tasks(self.conn)
        project_map: dict[int, Project] = {p.project_id: p for p in project_service.search_projects(self.conn)}
        student_map: dict[str, Student] = {s.student_id: s for s in student_service.list_students(self.conn)}
        self.overdue_tree.delete(*self.overdue_tree.get_children())
        for task in tasks:
            project: Project | None = project_map.get(task.project_id)
            owner: Student | None = student_map.get(task.assignee_id) if task.assignee_id else None
            self.overdue_tree.insert(
                "",
                "end",
                values=(
                    task.task_id,
                    project.title if project is not None else "-",
                    task.title,
                    f"{owner.student_id} {owner.name}" if owner is not None else "-",
                    task.deadline or "-",
                    task.status,
                ),
            )
        self.overdue_hint.set(
            f"共有 {len(tasks)} 条逾期任务（未完成且截止日期早于 {date.today().isoformat()}）。"
            if tasks
            else "当前没有逾期任务。"
        )


# ----------------------------------------------------------------------
# 主窗口
# ----------------------------------------------------------------------
class App(tk.Tk):
    """应用主窗口：顶部标题栏 + 左侧导航 + 右侧功能页 + 底部状态栏。"""

    def __init__(self, conn: sqlite3.Connection) -> None:
        super().__init__()
        self.conn: sqlite3.Connection = conn
        self.pages: dict[str, _Page] = {}
        self.nav_buttons: dict[str, tk.Button] = {}
        self.title(APP_TITLE)
        self.geometry(WINDOW_SIZE)
        self.minsize(1000, 640)
        self._configure_style()
        self._build_layout()
        self._create_pages()
        self.show_page("students")

    def _configure_style(self) -> None:
        """统一设置字体与表格行高，保证中文显示清晰。"""
        style: ttk.Style = ttk.Style(self)
        if "clam" in style.theme_names():
            style.theme_use("clam")
        style.configure(".", font=(FONT_FAMILY, 10))
        style.configure("Treeview", rowheight=28, font=(FONT_FAMILY, 10))
        style.configure("Treeview.Heading", font=(FONT_FAMILY, 10, "bold"))
        style.configure("TButton", padding=(10, 5))
        style.configure("TNotebook.Tab", padding=(14, 7))

    def _build_layout(self) -> None:
        self.configure(bg=COLOR_PAGE_BG)
        header: tk.Frame = tk.Frame(self, bg=COLOR_HEADER_BG, height=64)
        header.pack(side="top", fill="x")
        header.pack_propagate(False)
        tk.Label(
            header,
            text=APP_TITLE,
            font=(FONT_FAMILY, 16, "bold"),
            fg="white",
            bg=COLOR_HEADER_BG,
        ).pack(side="left", padx=24)
        tk.Label(
            header,
            text="Tkinter 界面 ｜ 分层架构：界面 → 业务 → SQLite",
            font=(FONT_FAMILY, 10),
            fg="#c7d2fe",
            bg=COLOR_HEADER_BG,
        ).pack(side="right", padx=24)

        self.status_var: tk.StringVar = tk.StringVar(value="就绪")
        self.status_label: tk.Label = tk.Label(
            self,
            textvariable=self.status_var,
            anchor="w",
            bg="#e2e8f0",
            fg="#334155",
            padx=16,
            pady=6,
        )
        self.status_label.pack(side="bottom", fill="x")

        body: tk.Frame = tk.Frame(self, bg=COLOR_PAGE_BG)
        body.pack(side="top", fill="both", expand=True)

        self.sidebar: tk.Frame = tk.Frame(body, bg=COLOR_SIDEBAR_BG, width=172)
        self.sidebar.pack(side="left", fill="y")
        self.sidebar.pack_propagate(False)
        tk.Label(
            self.sidebar,
            text="功能导航",
            font=(FONT_FAMILY, 10, "bold"),
            fg="#475569",
            bg=COLOR_SIDEBAR_BG,
            anchor="w",
            padx=20,
            pady=14,
        ).pack(fill="x")

        self.content: ttk.Frame = ttk.Frame(body)
        self.content.pack(side="left", fill="both", expand=True)
        self.content.grid_rowconfigure(0, weight=1)
        self.content.grid_columnconfigure(0, weight=1)

    def _create_pages(self) -> None:
        for key, text, page_cls in PAGE_BUILDERS:
            page: _Page = page_cls(self.content, self)
            page.grid(row=0, column=0, sticky="nsew")
            self.pages[key] = page
            button: tk.Button = tk.Button(
                self.sidebar,
                text=text,
                anchor="w",
                relief="flat",
                bd=0,
                padx=20,
                pady=12,
                font=(FONT_FAMILY, 11),
                bg=COLOR_SIDEBAR_BG,
                fg="#1f2937",
                activebackground="#dbeafe",
                activeforeground="#1f2937",
                cursor="hand2",
                command=lambda page_key=key: self.show_page(page_key),
            )
            button.pack(fill="x")
            self.nav_buttons[key] = button

    def show_page(self, key: str) -> None:
        """切换到指定功能页并刷新其数据。"""
        page: _Page = self.pages[key]
        page.tkraise()
        for page_key, button in self.nav_buttons.items():
            if page_key == key:
                button.configure(
                    bg=COLOR_ACTIVE_BG,
                    fg="white",
                    activebackground="#1d4ed8",
                    activeforeground="white",
                    font=(FONT_FAMILY, 11, "bold"),
                )
            else:
                button.configure(
                    bg=COLOR_SIDEBAR_BG,
                    fg="#1f2937",
                    activebackground="#dbeafe",
                    activeforeground="#1f2937",
                    font=(FONT_FAMILY, 11),
                )
        page.refresh()

    def set_status(self, message: str, level: str = "info") -> None:
        """在底部状态栏显示提示信息。

        :param message: 提示文字
        :param level: ``info`` / ``success`` / ``error``
        """
        colors: dict[str, str] = {
            "info": "#334155",
            "success": "#15803d",
            "error": "#b91c1c",
        }
        self.status_label.configure(fg=colors.get(level, colors["info"]))
        self.status_var.set(message)


# 页面注册表：(页面标识, 导航文字, 页面类)；放在页面类定义之后，便于直接引用
PAGE_BUILDERS: tuple[tuple[str, str, type[_Page]], ...] = (
    ("students", "学生管理", StudentsPage),
    ("projects", "项目管理", ProjectsPage),
    ("enrollments", "选题管理", EnrollPage),
    ("grades", "成绩管理", GradesPage),
    ("tasks", "任务进度", TasksPage),
    ("stats", "数据统计", StatsPage),
)


def run(conn: sqlite3.Connection) -> None:
    """启动图形界面主循环。

    :param conn: 由入口初始化并传入的数据库连接
    """
    app: App = App(conn)
    app.mainloop()
