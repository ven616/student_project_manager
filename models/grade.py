"""成绩实体。"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from models.base import row_to_dict, to_float, to_int, to_text


@dataclass
class Grade:
    """成绩实体，对应 ``grades`` 表的一行记录。

    一条成绩由「项目 + 学生」唯一确定，因此 ``Grade`` 不单独持有 grade_id。

    :ivar project_id: 项目编号
    :ivar student_id: 学号
    :ivar score: 分数，取值区间 ``0 ~ 100``
    :ivar comment: 教师评语
    """

    project_id: int
    student_id: str
    score: float
    comment: str = ""

    @classmethod
    def from_row(cls, row: Any) -> "Grade":
        """由数据库查询行构造成绩实体。

        :param row: ``sqlite3.Row`` 或字典
        :return: 成绩实体
        """
        data: dict[str, Any] = row_to_dict(row)
        return cls(
            project_id=to_int(data.get("project_id")),
            student_id=to_text(data.get("student_id")),
            score=to_float(data.get("score")),
            comment=to_text(data.get("comment")),
        )

    @property
    def is_pass(self) -> bool:
        """是否及格（>= 60 分）。"""
        return self.score >= 60

    def to_dict(self) -> dict[str, Any]:
        """转换为字典，便于界面层展示或序列化。"""
        return {
            "project_id": self.project_id,
            "student_id": self.student_id,
            "score": self.score,
            "comment": self.comment,
        }

    def __str__(self) -> str:
        """用于列表展示的简短描述。"""
        return f"{self.student_id} @ 项目{self.project_id}: {self.score}"