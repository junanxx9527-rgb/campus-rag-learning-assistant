"""Alembic 迁移的程序化入口。

应用启动时调用 upgrade_to_head() 把数据库迁到最新版本；CLI 下也可直接用
`alembic upgrade head`（两者共用 migrations/env.py，目标库均取自 config.DB_PATH）。
"""
from __future__ import annotations

from alembic import command
from alembic.config import Config

from .config import BASE_DIR, DB_PATH


def _alembic_config() -> Config:
    cfg = Config(str(BASE_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BASE_DIR / "migrations"))
    # 用配置中的 DB_PATH 覆盖 ini，确保程序化与 CLI、测试隔离目录都指向同一库
    cfg.set_main_option("sqlalchemy.url", f"sqlite:///{DB_PATH.as_posix()}")
    return cfg


def upgrade_to_head() -> None:
    command.upgrade(_alembic_config(), "head")
