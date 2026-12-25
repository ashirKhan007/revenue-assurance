"""Load, build and test, then update the cases. A step runs only if the one before it passed."""

import logging
import os
import subprocess
import sys
from datetime import date
from pathlib import Path

import psycopg

from revenue_assurance import cases
from revenue_assurance.config import DBT_DIR, Database
from revenue_assurance.ingest import ingest

log = logging.getLogger(__name__)
# The last purchase in the dataset. Final statuses are only known from this day on.
DATA_END_DATE = date(2018, 10, 17)


class DbtFailed(Exception):
    """A dbt model or test failed."""


def dbt_build(database: Database, as_of: date, check_olist_totals: bool) -> None:
    command = [
        str(Path(sys.executable).with_name("dbt")),
        "build",
        "--project-dir",
        str(DBT_DIR),
        "--profiles-dir",
        str(DBT_DIR),
        "--vars",
        f"{{as_of_date: '{as_of.isoformat()}', data_end_date: '{DATA_END_DATE.isoformat()}'}}",
    ]
    if not check_olist_totals:
        command += ["--exclude", "tag:olist_control"]
    result = subprocess.run(command, env={**os.environ, **database.as_env()}, check=False)
    if result.returncode != 0:
        raise DbtFailed(f"dbt build ended with code {result.returncode}")


def run(
    database: Database,
    data_dir: Path,
    as_of: date,
    check_olist_totals: bool,
    accept_drop: bool = False,
) -> None:
    ingest(database, data_dir)
    with psycopg.connect(**database.connect_args(), autocommit=True) as conn:
        run_id = conn.execute(
            "insert into ops.pipeline_run (as_of_date, status) values (%s, 'running') "
            "returning run_id",
            (as_of,),
        ).fetchone()[0]
        try:
            dbt_build(database, as_of, check_olist_totals)
            cases.sync(database, as_of, accept_drop)
        except BaseException as error:
            finish(conn, run_id, "failed", str(error))
            raise
        finish(conn, run_id, "succeeded", None)
    log.info("run %d finished, as of %s", run_id, as_of)


def finish(conn: psycopg.Connection, run_id: int, status: str, error: str | None) -> None:
    conn.execute(
        "update ops.pipeline_run set status = %s, error = %s, finished_at = now() "
        "where run_id = %s",
        (status, error, run_id),
    )
