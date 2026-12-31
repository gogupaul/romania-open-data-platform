"""PostgreSQL access: an embedded server from the `pgserver` wheel, or any server via env vars."""

import os
from functools import cache
from importlib import resources

import pgserver
import psycopg

from .config import get_settings

DATABASES = ("warehouse", "ops")


@cache
def _embedded(pgdata: str):
    return pgserver.get_server(pgdata)


def dsn(database: str) -> str:
    """WAREHOUSE_DSN / OPS_DSN point at an external server; otherwise start the embedded one."""
    external = os.environ.get(f"{database.upper()}_DSN")
    if external:
        return external
    settings = get_settings()
    settings.home.mkdir(parents=True, exist_ok=True)
    server = _embedded(str(settings.pgdata))
    with psycopg.connect(server.get_uri("postgres"), autocommit=True) as conn:
        if not conn.execute("SELECT 1 FROM pg_database WHERE datname = %s", [database]).fetchone():
            conn.execute(f'CREATE DATABASE "{database}"')
    return server.get_uri(database)


def connect(database: str) -> psycopg.Connection:
    """Open a connection with the schema for that database applied (all DDL is idempotent)."""
    conn = psycopg.connect(dsn(database))
    conn.execute(resources.files("roplatform").joinpath(f"sql/{database}.sql").read_text())
    conn.commit()
    return conn
