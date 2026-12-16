"""学生实体。"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from models.base import row_to_dict, to_text


@dataclass
class Student:
    """学生实体，对应 ``students`` 表的一行记录。

    :ivar student_id: 学号（业务主键，唯一，非空）
    :ivar name: 姓名
    :ivar class_name: 班级
    :ivar email: 邮箱
    :ivar phone: 联系电话
    """

    student_id: str
    name: str
    class_name: str = ""
    email: str = ""
    phone: str = ""

    @classmethod
    def from_row(cls, row: Any) -> "Student":
        """由数据库查询行构造学生实体。

        :param row: ``sqlite3.Row`` 或字典
        :return: 学生实体，缺失字段按空串处理
        """
        data: dict[str, Any] = row_to_dict(row)
        return cls(
            student_id=to_text(data.get("student_id")),
            name=to_text(data.get("name")),
            class_name=to_text(data.get("class_name")),
            email=to_text(data.get("email")),
            phone=to_text(data.get("phone")),
        )

    def to_dict(self) -> dict[str, str]:
        """转换为字典，便于界面层展示或序列化。"""
        return {
            "student_id": self.student_id,
            "name": self.name,
            "class_name": self.class_name,
            "email": self.email,
            "phone": self.phone,
        }

    def __str__(self) -> str:
        """用于列表展示的简短描述。"""
        return f"{self.student_id} {self.name}"