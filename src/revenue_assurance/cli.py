import argparse
import logging
import sys
from datetime import date
from pathlib import Path

import psycopg

from revenue_assurance.cases import SyncRefused, sync
from revenue_assurance.config import PROJECT_ROOT, ConfigError, Database, create_database
from revenue_assurance.contracts import ContractError
from revenue_assurance.download import download
from revenue_assurance.fault_test import fault_test
from revenue_assurance.ingest import LoadInProgress, ingest
from revenue_assurance.pipeline import DATA_END_DATE, DbtFailed, dbt_build, run

log = logging.getLogger("revenue_assurance")


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(prog="revenue_assurance")
    root.add_argument("--data-dir", type=Path, default=PROJECT_ROOT / "data")
    commands = root.add_subparsers(dest="command", required=True)
    commands.add_parser("download", help="fetch the source files from Kaggle")
    commands.add_parser("ingest", help="check and load the source files")
    commands.add_parser("create-database", help="make the database in POSTGRES_DB if it is missing")
    for name, text in (("build", "build and test the tables"), ("cases", "update the cases")):
        step = commands.add_parser(name, help=f"{text}, one step of run")
        step.add_argument("--as-of", type=date.fromisoformat, required=True)
    full = commands.add_parser("run", help="download, load, build and test everything")
    full.add_argument("--as-of", type=date.fromisoformat, default=DATA_END_DATE)
    full.add_argument(
        "--other-data",
        action="store_true",
        help="skip the checks against the known Olist totals",
    )
    full.add_argument(
        "--accept-drop",
        action="store_true",
        help="update the cases even if most problems of a rule disappeared at once",
    )
    fault = commands.add_parser("fault-test", help="plant known faults in a copy and count catches")
    fault.add_argument("--each", type=int, default=100, help="faults of each kind")
    fault.add_argument("--seed", type=int, default=7)
    fault.add_argument("--report", type=Path, help="also write the result table to this file")
    return root


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    try:
        if args.command == "download":
            download(args.data_dir)
        elif args.command == "ingest":
            ingest(Database.from_env(), args.data_dir)
        elif args.command == "create-database":
            create_database(Database.from_env())
        elif args.command == "build":
            dbt_build(Database.from_env(), args.as_of, args.as_of == DATA_END_DATE)
        elif args.command == "cases":
            sync(Database.from_env(), args.as_of)
        elif args.command == "fault-test":
            download(args.data_dir)
            table = fault_test(Database.from_env(), args.data_dir, args.each, args.seed)
            print(table)
            if args.report:
                args.report.write_text(table + "\n")
        else:
            database = Database.from_env()
            if not args.other_data:
                download(args.data_dir)
            # The known totals describe the final day, not an earlier one.
            olist_totals = not args.other_data and args.as_of == DATA_END_DATE
            run(database, args.data_dir, args.as_of, olist_totals, args.accept_drop)
    except (ConfigError, ContractError, LoadInProgress, DbtFailed, SyncRefused, OSError) as error:
        log.error("%s", error)
        return 1
    except psycopg.Error as error:
        log.error("database: %s", error)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
