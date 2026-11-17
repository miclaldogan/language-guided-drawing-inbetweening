"""Connection pool. Connections are autocommit; multi-statement work uses ``conn.transaction()``."""

from __future__ import annotations

from psycopg import Connection
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from .config import Settings


def create_pool(settings: Settings) -> ConnectionPool:
    return ConnectionPool(
        settings.database_url,
        min_size=settings.db_pool_min,
        max_size=settings.db_pool_max,
        kwargs={"autocommit": True, "row_factory": dict_row},
        open=False,
    )


def ping(conn: Connection) -> bool:
    return conn.execute("SELECT 1 AS ok").fetchone() is not None
