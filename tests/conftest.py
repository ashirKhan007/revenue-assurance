import csv
import os

import psycopg
import pytest

from revenue_assurance.config import Database
from revenue_assurance.contracts import CONTRACTS

TEST_DATABASE = f"revenue_test_{os.getpid()}"  # so two test runs can share one Postgres

# Invented rows, not taken from Olist. Two orders have two items and two payments, so a
# direct join of the two tables would double their totals.
ROWS = {
    "orders": [
        [
            "o1",
            "c1",
            "delivered",
            "2018-01-01 10:00:00",
            "2018-01-01 11:00:00",
            "2018-01-02 10:00:00",
            "2018-01-10 18:00:00",
            "2018-01-10 00:00:00",
        ],
        [
            "o2",
            "c2",
            "shipped",
            "2018-01-05 10:00:00",
            "2018-01-05 11:00:00",
            "2018-01-06 10:00:00",
            "",
            "2018-01-20 00:00:00",
        ],
        ["o3", "c3", "canceled", "2018-02-01 10:00:00", "", "", "", "2018-02-20 00:00:00"],
        [
            "o4",
            "c4",
            "delivered",
            "2018-03-01 10:00:00",
            "2018-03-01 11:00:00",
            "2018-03-02 10:00:00",
            "2018-03-25 00:00:01",
            "2018-03-20 00:00:00",
        ],
    ],
    "order_items": [
        ["o1", "1", "p1", "s1", "2018-01-03 00:00:00", "10.10", "1.00"],
        ["o1", "2", "p1", "s1", "2018-01-03 00:00:00", "10.10", "1.00"],
        ["o2", "1", "p2", "s1", "2018-01-07 00:00:00", "50.00", "5.00"],
        ["o4", "1", "p1", "s1", "2018-03-03 00:00:00", "10.10", "1.00"],
        ["o4", "2", "p2", "s2", "2018-03-03 00:00:00", "50.00", "5.00"],
    ],
    "order_payments": [
        ["o1", "1", "credit_card", "1", "20.20"],
        ["o1", "2", "voucher", "1", "2.00"],
        ["o2", "1", "boleto", "1", "55.00"],
        ["o3", "1", "credit_card", "3", "80.00"],
        ["o4", "1", "credit_card", "6", "60.00"],
        ["o4", "2", "voucher", "1", "13.10"],
    ],
    "order_reviews": [
        [
            "r1",
            "o1",
            "5",
            "",
            "two\nlines, one review",
            "2018-01-11 00:00:00",
            "2018-01-12 00:00:00",
        ],
    ],
    "customers": [
        ["c1", "u1", "01001", "sao paulo", "SP"],
        ["c2", "u1", "01001", "sao paulo", "SP"],
        ["c3", "u2", "20000", "rio de janeiro", "RJ"],
        ["c4", "u3", "30000", "belo horizonte", "MG"],
    ],
    "sellers": [["s1", "01001", "sao paulo", "SP"], ["s2", "20000", "rio de janeiro", "RJ"]],
    "products": [
        ["p1", "beleza", "10", "20", "1", "200", "10", "10", "10"],
        ["p2", "", "", "", "", "", "", "", ""],
    ],
    "geolocation": [["01001", "-23.5", "-46.6", "sao paulo", "SP"]],
    "category_translation": [["beleza", "beauty"]],
}


class SourceFiles:
    """A folder of small source files that a test can change."""

    def __init__(self, folder):
        self.folder = folder
        for contract in CONTRACTS:
            self.write(contract.table, ROWS[contract.table])

    def path(self, table):
        return self.folder / next(c.file_name for c in CONTRACTS if c.table == table)

    def write(self, table, rows, columns=None):
        contract = next(c for c in CONTRACTS if c.table == table)
        # The real translation file starts with a byte order mark, so this one does too.
        encoding = "utf-8-sig" if table == "category_translation" else "utf-8"
        with self.path(table).open("w", encoding=encoding, newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(columns or contract.columns)
            writer.writerows(rows)


@pytest.fixture
def files(tmp_path):
    return SourceFiles(tmp_path)


@pytest.fixture
def database():
    """An empty database per test. It never touches the one named in POSTGRES_DB."""
    if not os.environ.get("POSTGRES_PASSWORD"):
        pytest.fail("these tests need Postgres: set POSTGRES_PASSWORD (see README)")
    main = Database.from_env()
    assert main.name != TEST_DATABASE
    test = Database(main.host, main.port, main.user, main.password, TEST_DATABASE)
    with psycopg.connect(**main.connect_args(), autocommit=True) as admin:
        admin.execute(f"drop database if exists {TEST_DATABASE} with (force)")
        admin.execute(f"create database {TEST_DATABASE}")
        yield test
        admin.execute(f"drop database {TEST_DATABASE} with (force)")


@pytest.fixture
def query(database):
    def run(statement):
        with psycopg.connect(**database.connect_args()) as conn:
            return conn.execute(statement).fetchall()

    return run
