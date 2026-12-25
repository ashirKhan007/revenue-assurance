import psycopg
import pytest
from conftest import ROWS

from revenue_assurance import ingest as module
from revenue_assurance.contracts import CONTRACTS, ContractError
from revenue_assurance.ingest import LoadInProgress, ingest

STATUSES = "select status, count(*) from ops.load_batch group by status order by status"


def test_first_load_takes_every_row(database, files, query):
    assert ingest(database, files.folder) == {t: len(rows) for t, rows in ROWS.items()}
    assert query("select customer_zip_code_prefix from raw.customers limit 1") == [("01001",)]
    assert query("select review_comment_message from raw.order_reviews") == [
        ("two\nlines, one review",)
    ]


def test_same_files_again_load_nothing(database, files, query):
    ingest(database, files.folder)
    assert ingest(database, files.folder) == {}
    assert query("select count(*) from raw.orders") == [(4,)]
    assert query(STATUSES) == [("loaded", len(CONTRACTS))]


def test_changed_file_is_added_and_the_old_version_stays(database, files, query):
    ingest(database, files.folder)
    files.write("order_payments", ROWS["order_payments"][:-1])
    assert ingest(database, files.folder) == {"order_payments": 5}
    assert query(
        "select count(*) from raw.order_payments group by _batch_id order by _batch_id"
    ) == [(6,), (5,)]


def test_going_back_to_an_older_version_loads_it_again(database, files):
    ingest(database, files.folder)
    files.write("order_payments", ROWS["order_payments"][:-1])
    ingest(database, files.folder)
    files.write("order_payments", ROWS["order_payments"])
    assert ingest(database, files.folder) == {"order_payments": 6}


def test_bad_columns_stop_the_run_before_the_database_is_touched(database, files, query):
    files.write("category_translation", [], columns=["wrong"])
    with pytest.raises(ContractError):
        ingest(database, files.folder)
    assert query("select count(*) from pg_namespace where nspname = 'raw'") == [(0,)]


def test_broken_row_leaves_nothing_behind_in_any_table(database, files, query):
    # Products loads after orders, so orders was already written when this fails.
    with files.path("products").open("a") as handle:
        handle.write("only,three,values\n")
    with pytest.raises(psycopg.Error):
        ingest(database, files.folder)
    assert query("select count(*) from raw.orders") == [(0,)]
    assert query(STATUSES) == [("failed", len(CONTRACTS))]
    assert "olist_products_dataset.csv" in query("select error from ops.load_batch")[0][0]

    files.write("products", ROWS["products"])
    ingest(database, files.folder)
    assert query("select count(*) from raw.orders") == [(4,)]


def test_failed_update_keeps_the_previous_version_current(database, files, query):
    ingest(database, files.folder)
    with files.path("order_payments").open("a") as handle:
        handle.write("broken\n")
    with pytest.raises(psycopg.Error):
        ingest(database, files.folder)
    assert query("select count(*) from raw.order_payments") == [(6,)]


def test_second_load_at_the_same_time_is_refused(database, files):
    with psycopg.connect(**database.connect_args()) as other:
        other.execute("select pg_advisory_lock(%s)", (module.LOCK_KEY,))
        with pytest.raises(LoadInProgress):
            ingest(database, files.folder)
