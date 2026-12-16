"""全局配置模块。

集中管理项目路径与数据库配置，避免各模块硬编码路径。
"""

from __future__ import annotations

from pathlib import Path

# 项目根目录：config.py 所在目录，保证从任意工作目录运行时路径都正确
BASE_DIR: Path = Path(__file__).resolve().parent

# 数据库文件路径（与 main.py 同级，文件名为 project.db）
DB_PATH: Path = BASE_DIR / "project.db"

# SQL 建表脚本路径（数据库层初始化时读取）
SCHEMA_PATH: Path = BASE_DIR / "database" / "schema.sql"