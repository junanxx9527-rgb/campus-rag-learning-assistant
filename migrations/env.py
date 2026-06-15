"""Alembic 运行环境。

目标库统一取自 backend.config.DB_PATH（支持 CAMPUS_DATA_DIR 覆盖），
因此 CLI、程序化启动迁移、以及测试隔离目录都作用于同一数据库。
迁移脚本使用原生 SQL（op.execute），不依赖 SQLAlchemy ORM 模型。
"""
from __future__ import annotations

from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, pool

from backend.config import DB_PATH

config = context.config

# 用 config.DB_PATH 覆盖 ini 中的占位 URL
config.set_main_option("sqlalchemy.url", f"sqlite:///{DB_PATH.as_posix()}")

if config.config_file_name is not None:
    try:
        fileConfig(config.config_file_name)
    except Exception:
        pass

target_metadata = None      # 使用手写 SQL 迁移，不做 autogenerate


def run_migrations_offline() -> None:
    context.configure(
        url=config.get_main_option("sqlalchemy.url"),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
