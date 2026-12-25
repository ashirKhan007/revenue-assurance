"""Load the source files into the raw schema.

Rules this module keeps:
- every file is checked before any file is loaded;
- a file whose content is already the current version is skipped;
- all files of a run are loaded in one transaction, so a crash leaves nothing half done;
- older versions stay in raw, marked by batch_id.
"""

import logging
from dataclasses import dataclass
from pathlib import Path

import psycopg
from psycopg import sql

from revenue_assurance.config import Database
from revenue_assurance.contracts import CONTRACTS, FileContract, check_file, file_sha256

log = logging.getLogger(__name__)
CHUNK = 1024 * 1024
LOCK_KEY = 7_201_801  # any fixed number: it stops two loads from running at once

OPS_DDL = """
create schema if not exists raw;
create schema if not exists ops;
create table if not exists ops.load_batch (
    batch_id bigint generated always as identity primary key,
    table_name text not null,
    file_name text not null,
    file_sha256 text not null,
    row_count bigint,
    status text not null check (status in ('running', 'loaded', 'failed')),
    started_at timestamptz not null default now(),
    finished_at timestamptz,
    error text
);
create index if not exists load_batch_current
    on ops.load_batch (table_name, batch_id desc) where status = 'loaded';
create table if not exists ops.pipeline_run (
    run_id bigint generated always as identity primary key,
    as_of_date date not null,
    status text not null check (status in ('running', 'succeeded', 'failed')),
    started_at timestamptz not null default now(),
    finished_at timestamptz,
    error text
);
"""


class LoadInProgress(Exception):
    """Another load holds the lock."""


@dataclass(frozen=True)
class PendingLoad:
    contract: FileContract
    path: Path
    sha256: str
    batch_id: int


def prepare_schema(conn: psycopg.Connection) -> None:
    conn.execute(OPS_DDL)
    for contract in CONTRACTS:
        columns = sql.SQL(", ").join(
            sql.SQL("{} text").format(sql.Identifier(c)) for c in contract.columns
        )
        table = sql.Identifier("raw", contract.table)
        conn.execute(
            sql.SQL(
                "create table if not exists {} "
                "(_batch_id bigint not null references ops.load_batch, {})"
            ).format(table, columns)
        )
        conn.execute(
            sql.SQL("create index if not exists {} on {} (_batch_id)").format(
                sql.Identifier(f"{contract.table}_batch"), table
            )
        )


def current_sha(conn: psycopg.Connection, table: str) -> str | None:
    row = conn.execute(
        "select file_sha256 from ops.load_batch "
        "where table_name = %s and status = 'loaded' order by batch_id desc limit 1",
        (table,),
    ).fetchone()
    return row[0] if row else None


def copy_file(conn: psycopg.Connection, load: PendingLoad) -> int:
    columns = sql.SQL(", ").join(map(sql.Identifier, load.contract.columns))
    incoming = sql.Identifier(f"incoming_{load.contract.table}")
    conn.execute(
        sql.SQL("create temp table {} ({}) on commit drop").format(
            incoming,
            sql.SQL(", ").join(
                sql.SQL("{} text").format(sql.Identifier(c)) for c in load.contract.columns
            ),
        )
    )
    statement = sql.SQL(
        "copy {} ({}) from stdin with (format csv, header true, encoding 'UTF8')"
    ).format(incoming, columns)
    with conn.cursor() as cursor, load.path.open("rb") as source:
        with cursor.copy(statement) as copy:
            while chunk := source.read(CHUNK):
                copy.write(chunk)
    return conn.execute(
        sql.SQL("insert into {} (_batch_id, {}) select %s, {} from {}").format(
            sql.Identifier("raw", load.contract.table), columns, columns, incoming
        ),
        (load.batch_id,),
    ).rowcount


def ingest(database: Database, data_dir: Path) -> dict[str, int]:
    """Load new or changed files. Returns rows loaded per table; skipped tables are left out."""
    checked = [(c, check_file(c, data_dir)) for c in CONTRACTS]

    # The log connection commits on its own, so a failure is recorded after the load rolls back.
    with (
        psycopg.connect(**database.connect_args(), autocommit=True) as journal,
        psycopg.connect(**database.connect_args()) as conn,
    ):
        if not journal.execute("select pg_try_advisory_lock(%s)", (LOCK_KEY,)).fetchone()[0]:
            raise LoadInProgress("another load is running")
        with journal.transaction():
            prepare_schema(journal)
        # We hold the lock, so a batch still marked running belongs to a load that died.
        journal.execute(
            "update ops.load_batch set status = 'failed', finished_at = now(), "
            "error = 'process stopped before the load finished' where status = 'running'"
        )

        pending = []
        for contract, path in checked:
            sha = file_sha256(path)
            if sha == current_sha(journal, contract.table):
                log.info("%s: unchanged, skipped", contract.file_name)
                continue
            batch_id = journal.execute(
                "insert into ops.load_batch (table_name, file_name, file_sha256, status) "
                "values (%s, %s, %s, 'running') returning batch_id",
                (contract.table, contract.file_name, sha),
            ).fetchone()[0]
            pending.append(PendingLoad(contract, path, sha, batch_id))

        loaded = {}
        current = None
        try:
            with conn.transaction():
                for load in pending:
                    current = load.contract.file_name
                    rows = copy_file(conn, load)
                    conn.execute(
                        "update ops.load_batch set status = 'loaded', row_count = %s, "
                        "finished_at = now() where batch_id = %s",
                        (rows, load.batch_id),
                    )
                    loaded[load.contract.table] = rows
                    log.info("%s: %d rows", current, rows)
        except BaseException as error:
            journal.execute(
                "update ops.load_batch set status = 'failed', finished_at = now(), error = %s "
                "where batch_id = any(%s)",
                (f"{current}: {error}"[:2000], [p.batch_id for p in pending]),
            )
            raise
        return loaded
