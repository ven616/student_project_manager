"""任务实体。

一个项目下可有多个任务，任务状态在“未开始 / 进行中 / 已完成”之间流转，
用于进度跟踪与逾期提示。对应数据库 ``tasks`` 表。
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any

from models.base import row_to_dict, to_int, to_text

# 任务状态取值（与 schema.sql 中 tasks.status 的 CHECK 约束保持一致）
TASK_STATUS_CHOICES: tuple[str, ...] = ("未开始", "进行中", "已完成")

# 允许的状态流转：键为当前状态，值为可流转到的目标状态集合。
# 规则：未开始可直接进入进行中或已完成；进行中可回到未开始或进入已完成；
#       已完成允许重开为进行中（任务返工场景），体现三态之间的双向流转。
TASK_STATUS_TRANSITIONS: dict[str, tuple[str, ...]] = {
    "未开始": ("进行中", "已完成"),
    "进行中": ("未开始", "已完成"),
    "已完成": ("进行中",),
}


@dataclass
class Task:
    """任务实体，对应 ``tasks`` 表的一行记录。

    :ivar task_id: 任务编号，新建时传 0，由数据库自增生成
    :ivar project_id: 所属项目编号
    :ivar title: 任务标题
    :ivar description: 任务详情
    :ivar assignee_id: 负责人学号，``""`` 表示尚未分配
    :ivar deadline: 截止日期，格式 ``YYYY-MM-DD``，``""`` 表示无期限
    :ivar status: 任务状态，取 ``未开始`` / ``进行中`` / ``已完成``
    """

    task_id: int
    project_id: int
    title: str
    description: str = ""
    assignee_id: str = ""
    deadline: str = ""
    status: str = "未开始"

    @classmethod
    def from_row(cls, row: Any) -> "Task":
        """由数据库查询行构造任务实体。

        :param row: ``sqlite3.Row`` 或字典
        :return: 任务实体，缺失字段按默认值处理
        """
        data: dict[str, Any] = row_to_dict(row)
        return cls(
            task_id=to_int(data.get("task_id")),
            project_id=to_int(data.get("project_id")),
            title=to_text(data.get("title")),
            description=to_text(data.get("description")),
            assignee_id=to_text(data.get("assignee_id")),
            deadline=to_text(data.get("deadline")),
            status=to_text(data.get("status")) or "未开始",
        )

    @property
    def is_done(self) -> bool:
        """任务是否已完成。"""
        return self.status == "已完成"

    def is_overdue(self, today: date | None = None) -> bool:
        """判断任务是否逾期：未完成且截止日期早于参考日期。

        :param today: 参考日期，默认取当天；传入固定日期便于测试
        :return: 逾期返回 ``True``；无截止日期或已完成返回 ``False``
        """
        if self.is_done or not self.deadline:
            return False
        reference: date = today if today is not None else date.today()
        try:
            due: date = date.fromisoformat(self.deadline)
        except ValueError:
            # 脏数据中的非法日期不应当让界面崩溃，简单视为不逾期
            return False
        return due < reference

    def to_dict(self) -> dict[str, Any]:
        """转换为字典，便于界面层展示或序列化。"""
        return {
            "task_id": self.task_id,
            "project_id": self.project_id,
            "title": self.title,
            "description": self.description,
            "assignee_id": self.assignee_id,
            "deadline": self.deadline,
            "status": self.status,
        }

    def __str__(self) -> str:
        """用于列表展示的简短描述。"""
        return f"[{self.task_id}] {self.title}（{self.status}）"
