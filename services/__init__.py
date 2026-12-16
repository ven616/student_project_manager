"""services 包：业务逻辑层对外出口。"""

from __future__ import annotations

from services import (
    grade_service,
    project_service,
    stats_service,
    student_service,
    task_service,
)

__all__ = [
    "grade_service",
    "project_service",
    "stats_service",
    "student_service",
    "task_service",
]
