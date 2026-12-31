"""程序入口。

流程：初始化数据库 -> 建立连接 -> 启动 Tkinter 图形界面。
命令行界面仍保留：运行 ``python main.py --cli`` 即可使用。
若当前 Python 未安装 tkinter（部分精简发行版），程序会给出提示并自动降级到命令行界面。
本文件不承载任何业务规则，业务逻辑在 services 层，界面在 ui 层。
"""

from __future__ import annotations

import sys
from contextlib import closing

from config import DB_PATH
from database import db


def _tkinter_available() -> bool:
    """检测当前 Python 是否可导入 tkinter（不创建窗口）。

    :return: 可用返回 ``True``
    """
    try:
        import tkinter  # noqa: F401
    except Exception:
        return False
    return True


def main() -> None:
    """启动流程：初始化数据库，然后进入图形界面或命令行界面。"""
    use_cli: bool = "--cli" in sys.argv[1:]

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
            if use_cli:
                from ui import cli

                cli.run(conn)
                return
            if not _tkinter_available():
                print("[提示] 当前 Python 未安装 tkinter，无法启动图形界面。")
                print("[提示] 如需图形界面请使用带 Tk 的 Python（如官方安装包）运行；本次自动改用命令行界面。")
                from ui import cli

                cli.run(conn)
                return
            from ui import gui

            gui.run(conn)
    except KeyboardInterrupt:
        print("\n已中断，程序退出。")
    except db.DatabaseError as exc:
        print(f"[失败] 数据库连接异常：{exc}")
        raise SystemExit(1) from exc


if __name__ == "__main__":
    main()
