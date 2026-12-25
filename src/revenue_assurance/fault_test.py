"""Plant known faults in a copy of the data and count how many the rules catch.

The real data has no duplicate payments and only one missing one, so it cannot show whether
the rules would notice. This test can, because it knows every fault it planted. It uses its own
database, and its numbers are never mixed with the real ones.
"""

import csv
import logging
import random
import tempfile
from collections import defaultdict
from decimal import Decimal
from pathlib import Path

import psycopg

from revenue_assurance.config import Database
from revenue_assurance.contracts import CONTRACTS
from revenue_assurance.pipeline import DATA_END_DATE, run

log = logging.getLogger(__name__)
DATABASE = "revenue_fault_test"
CENT = Decimal("0.01")

# Kind of fault, and the rule that should notice it.
KINDS = {
    "payment missing": "R4",
    "payment recorded twice": "R4",
    "payment amount changed by more than R$1": "R4",
    "payment amount changed by R$1 or less": "R4",
    "one item of several missing": "R4",
    "all items missing": "R5",
    "delivery date missing": "R5",
}


def read(folder: Path, table: str) -> tuple[Path, list[dict]]:
    name = next(c.file_name for c in CONTRACTS if c.table == table)
    with (folder / name).open(encoding="utf-8-sig", newline="") as handle:
        return folder / name, list(csv.DictReader(handle))


def write(path: Path, rows: list[dict]) -> None:
    path.unlink()  # it is a link to the real file, which must not change
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def by_order(rows: list[dict]) -> dict[str, list[dict]]:
    grouped = defaultdict(list)
    for row in rows:
        grouped[row["order_id"]].append(row)
    return grouped


def plant(folder: Path, clean_orders: set[str], each: int, seed: int) -> dict[str, str]:
    """Change the files in folder. Returns the kind of fault for each changed order."""
    rng = random.Random(seed)
    orders_path, orders = read(folder, "orders")
    items_path, items = read(folder, "order_items")
    payments_path, payments = read(folder, "order_payments")
    items_of, payments_of = by_order(items), by_order(payments)

    pool = [
        o
        for o in orders
        if o["order_id"] in clean_orders
        and o["order_status"] == "delivered"
        and len(payments_of[o["order_id"]]) == 1
        and Decimal(payments_of[o["order_id"]][0]["payment_value"]) > 10
    ]
    rng.shuffle(pool)
    planted, dropped = {}, set()

    def take(kind: str, wanted=lambda order_id: True) -> list[dict]:
        chosen = [o for o in pool if o["order_id"] not in planted and wanted(o["order_id"])][:each]
        if len(chosen) < each:
            raise ValueError(f"only {len(chosen)} orders can carry the fault '{kind}'")
        planted.update({o["order_id"]: kind for o in chosen})
        return chosen

    for order in take("payment missing"):
        dropped.add(id(payments_of[order["order_id"]][0]))
    for order in take("payment recorded twice"):
        payment = payments_of[order["order_id"]][0]
        # Some real orders start at 2, so the copy takes the next free number.
        number = int(payment["payment_sequential"]) + 1
        payments.append({**payment, "payment_sequential": str(number)})
    for kind, low, high in (
        ("payment amount changed by more than R$1", 101, 1000),
        ("payment amount changed by R$1 or less", 1, 90),
    ):
        for order in take(kind):
            payment = payments_of[order["order_id"]][0]
            change = rng.choice((-1, 1)) * rng.randint(low, high) * CENT
            payment["payment_value"] = str(Decimal(payment["payment_value"]) + change)
    for order in take("one item of several missing", lambda o: len(items_of[o]) > 1):
        dropped.add(id(items_of[order["order_id"]][-1]))
    for order in take("all items missing"):
        dropped.update(id(item) for item in items_of[order["order_id"]])
    for order in take("delivery date missing"):
        order["order_delivered_customer_date"] = ""

    write(orders_path, orders)
    write(items_path, [i for i in items if id(i) not in dropped])
    write(payments_path, [p for p in payments if id(p) not in dropped])
    return planted


def detections(database: Database) -> set[tuple[str, str]]:
    with psycopg.connect(**database.connect_args()) as conn:
        return set(
            conn.execute(
                "select rule_id, entity_id from marts.detected_exceptions "
                "where entity_type = 'order'"
            )
        )


def score(planted: dict[str, str], new: set[tuple[str, str]]) -> str:
    lines = ["| Planted fault | Planted | Caught | Rule |", "| --- | --- | --- | --- |"]
    for kind, rule in KINDS.items():
        orders = [order for order, k in planted.items() if k == kind]
        caught = sum((rule, order) in new for order in orders)
        lines.append(f"| {kind} | {len(orders)} | {caught} | {rule} |")
    false_alarms = sum(order not in planted for _, order in new)
    lines += ["", f"False alarms on orders without a planted fault: {false_alarms}"]
    return "\n".join(lines)


def fault_test(main: Database, data_dir: Path, each: int, seed: int) -> str:
    database = Database(main.host, main.port, main.user, main.password, DATABASE)
    if main.name == DATABASE:
        raise ValueError(f"POSTGRES_DB must not be {DATABASE}, which this test deletes")
    with (
        tempfile.TemporaryDirectory() as tmp,
        psycopg.connect(**main.connect_args(), autocommit=True) as admin,
    ):
        folder = Path(tmp)
        for contract in CONTRACTS:
            (folder / contract.file_name).symlink_to((data_dir / contract.file_name).resolve())
        admin.execute(f"drop database if exists {DATABASE} with (force)")
        admin.execute(f"create database {DATABASE}")
        try:
            run(database, folder, DATA_END_DATE, check_olist_totals=False)
            before = detections(database)
            with psycopg.connect(**database.connect_args()) as conn:
                everyone = {r[0] for r in conn.execute("select order_id from marts.fct_orders")}
            planted = plant(folder, everyone - {order for _, order in before}, each, seed)
            log.info("planted %d faults", len(planted))
            run(database, folder, DATA_END_DATE, check_olist_totals=False)
            return score(planted, detections(database) - before)
        finally:
            admin.execute(f"drop database if exists {DATABASE} with (force)")
