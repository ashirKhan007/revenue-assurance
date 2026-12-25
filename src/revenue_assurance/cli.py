import argparse
import logging
import sys
from datetime import date
from pathlib import Path

import psycopg

from revenue_assurance.config import PROJECT_ROOT, ConfigError, Database
from revenue_assurance.contracts import ContractError
from revenue_assurance.download import download
from revenue_assurance.ingest import LoadInProgress, ingest
from revenue_assurance.pipeline import DATA_END_DATE, DbtFailed, run

log = logging.getLogger("revenue_assurance")


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(prog="revenue_assurance")
    root.add_argument("--data-dir", type=Path, default=PROJECT_ROOT / "data")
    commands = root.add_subparsers(dest="command", required=True)
    commands.add_parser("download", help="fetch the source files from Kaggle")
    commands.add_parser("ingest", help="check and load the source files")
    full = commands.add_parser("run", help="download, load, build and test everything")
    full.add_argument("--as-of", type=date.fromisoformat, default=DATA_END_DATE)
    full.add_argument(
        "--other-data",
        action="store_true",
        help="skip the checks against the known Olist totals",
    )
    return root


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    try:
        if args.command == "download":
            download(args.data_dir)
        elif args.command == "ingest":
            ingest(Database.from_env(), args.data_dir)
        else:
            database = Database.from_env()
            if not args.other_data:
                download(args.data_dir)
            # The known totals describe the final day, not an earlier one.
            olist_totals = not args.other_data and args.as_of == DATA_END_DATE
            run(database, args.data_dir, args.as_of, olist_totals)
    except (ConfigError, ContractError, LoadInProgress, DbtFailed, OSError) as error:
        log.error("%s", error)
        return 1
    except psycopg.Error as error:
        log.error("database: %s", error)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
