"""项目实体。"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from models.base import row_to_dict, to_int, to_text

# 项目状态取值（与 schema.sql 中 projects.status 的 CHECK 约束保持一致）
PROJECT_STATUS_CHOICES: tuple[str, ...] = ("未开始", "进行中", "已结束")


@dataclass
class Project:
    """项目（课题）实体，对应 ``projects`` 表的一行记录。

    :ivar project_id: 项目编号，新建时传 0 或 ``None``，由数据库自增生成
    :ivar title: 项目名称
    :ivar description: 项目简介
    :ivar teacher: 指导教师
    :ivar deadline: 截止日期，格式 ``YYYY-MM-DD``
    :ivar capacity: 名额上限，``0`` 表示不限人数
    :ivar status: 项目状态，取 ``未开始`` / ``进行中`` / ``已结束``
    """

    project_id: int
    title: str
    description: str = ""
    teacher: str = ""
    deadline: str = ""
    capacity: int = 0
    status: str = "进行中"

    @classmethod
    def from_row(cls, row: Any) -> "Project":
        """由数据库查询行构造项目实体。

        :param row: ``sqlite3.Row`` 或字典
        :return: 项目实体，缺失字段按默认值处理
        """
        data: dict[str, Any] = row_to_dict(row)
        return cls(
            project_id=to_int(data.get("project_id")),
            title=to_text(data.get("title")),
            description=to_text(data.get("description")),
            teacher=to_text(data.get("teacher")),
            deadline=to_text(data.get("deadline")),
            capacity=to_int(data.get("capacity")),
            status=to_text(data.get("status")) or "进行中",
        )

    @property
    def is_unlimited(self) -> bool:
        """是否不限制名额（``capacity <= 0``）。"""
        return self.capacity <= 0

    @property
    def is_active(self) -> bool:
        """项目是否处于进行中状态。"""
        return self.status == "进行中"

    def to_dict(self) -> dict[str, Any]:
        """转换为字典，便于界面层展示或序列化。"""
        return {
            "project_id": self.project_id,
            "title": self.title,
            "description": self.description,
            "teacher": self.teacher,
            "deadline": self.deadline,
            "capacity": self.capacity,
            "status": self.status,
        }

    def __str__(self) -> str:
        """用于列表展示的简短描述。"""
        return f"[{self.project_id}] {self.title}（{self.teacher}）"