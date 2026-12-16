"""程序入口。

流程：初始化数据库 -> 建立连接 -> 启动命令行界面。
本文件不承载任何业务规则，业务逻辑在 services 层，界面在 ui 层。
"""

from __future__ import annotations

from contextlib import closing

from config import DB_PATH
from database import db
from ui import cli


def main() -> None:
    """启动流程：初始化数据库，然后进入 CLI 主循环。"""
    try:
        db.init_db()
    except db.DatabaseError as exc:
        # 初始化失败时给出明确提示，并以非零状态退出
        print(f"[失败] 数据库初始化未完成：{exc}")
        raise SystemExit(1) from exc

    print("[完成] 数据库初始化成功")
    print(f"[信息] 数据库文件：{DB_PATH}")

    try:
        # 全程复用同一个连接；with closing 保证退出时关闭
        with closing(db.get_conn()) as conn:
            cli.run(conn)
    except KeyboardInterrupt:
        print("\n已中断，程序退出。")
    except db.DatabaseError as exc:
        print(f"[失败] 数据库连接异常：{exc}")
        raise SystemExit(1) from exc


if __name__ == "__main__":
    main()