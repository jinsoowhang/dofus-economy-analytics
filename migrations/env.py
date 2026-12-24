from __future__ import annotations

from logging.config import fileConfig
from pathlib import Path

from alembic import context
from sqlalchemy import inspect
from sqlalchemy.engine import Connection

from dofus_touch_economy import models  # noqa: F401
from dofus_touch_economy.config import Settings
from dofus_touch_economy.database import Base, create_engine_for_url
from dofus_touch_economy.services.backup_storage import backup_database

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    context.configure(
        url=Settings.from_env().database_url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )

    with context.begin_transaction():
        context.run_migrations()


def migrate_connection(connection: Connection, settings: Settings) -> None:
    database = connection.engine.url.database
    if settings.accounts_enabled and database not in (None, "", ":memory:"):
        database_path = Path(database)
        if inspect(connection.engine).has_table("items"):
            backup_database(database_path, f"{database_path.stem}-before-migration")
    context.configure(connection=connection, target_metadata=target_metadata, compare_type=True)
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    settings = Settings.from_env()
    supplied_connection = config.attributes.get("connection")
    if supplied_connection is not None:
        migrate_connection(supplied_connection, settings)
        return
    engine = create_engine_for_url(settings.database_url)
    try:
        with engine.connect() as connection:
            migrate_connection(connection, settings)
    finally:
        engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
