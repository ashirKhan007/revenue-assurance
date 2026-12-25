"""Settings come from environment variables only, so no credential is in the code."""

import os
from dataclasses import dataclass
from pathlib import Path

import psycopg
from psycopg import sql

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DBT_DIR = PROJECT_ROOT / "dbt"


class ConfigError(Exception):
    """A required setting is missing."""


@dataclass(frozen=True)
class Database:
    host: str
    port: int
    user: str
    password: str
    name: str

    @classmethod
    def from_env(cls) -> "Database":
        password = os.environ.get("POSTGRES_PASSWORD")
        if not password:
            raise ConfigError("POSTGRES_PASSWORD is not set. Copy .env.example to .env first.")
        return cls(
            host=os.environ.get("POSTGRES_HOST", "localhost"),
            port=int(os.environ.get("POSTGRES_PORT", "5432")),
            user=os.environ.get("POSTGRES_USER", "revenue"),
            password=password,
            name=os.environ.get("POSTGRES_DB", "revenue"),
        )

    def connect_args(self) -> dict:
        return {
            "host": self.host,
            "port": self.port,
            "user": self.user,
            "password": self.password,
            "dbname": self.name,
        }

    def as_env(self) -> dict[str, str]:
        return {
            "POSTGRES_HOST": self.host,
            "POSTGRES_PORT": str(self.port),
            "POSTGRES_USER": self.user,
            "POSTGRES_PASSWORD": self.password,
            "POSTGRES_DB": self.name,
        }


def create_database(database: Database) -> None:
    """Make the database if it is missing. An existing one is left as it is."""
    with psycopg.connect(
        **{**database.connect_args(), "dbname": "postgres"}, autocommit=True
    ) as conn:
        if not conn.execute(
            "select 1 from pg_database where datname = %s", (database.name,)
        ).fetchone():
            conn.execute(sql.SQL("create database {}").format(sql.Identifier(database.name)))
