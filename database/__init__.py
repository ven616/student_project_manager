"""database 包：数据库层对外出口。

对上层只暴露连接与初始化接口，隐藏具体实现细节。
"""

from __future__ import annotations

from database.db import (
    DatabaseError,
    check_schema,
    execute,
    fetch_all,
    fetch_one,
    get_conn,
    init_db,
)

__all__ = [
    "DatabaseError",
    "check_schema",
    "execute",
    "fetch_all",
    "fetch_one",
    "get_conn",
    "init_db",
]