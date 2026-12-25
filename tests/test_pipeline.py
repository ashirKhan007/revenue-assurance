from datetime import date
from decimal import Decimal

import pytest
from conftest import ROWS

from revenue_assurance.pipeline import DATA_END_DATE, DbtFailed, run


def test_order_totals_on_the_last_day(database, files, query):
    run(database, files.folder, DATA_END_DATE, check_olist_totals=False)
    assert query(
        "select order_id, order_status, item_count, seller_count, expected_total, paid_total, "
        "payment_difference, is_late from marts.fct_orders order by order_id"
    ) == [
        ("o1", "delivered", 2, 1, Decimal("22.20"), Decimal("22.20"), Decimal("0.00"), False),
        ("o2", "shipped", 1, 1, Decimal("55.00"), Decimal("55.00"), Decimal("0.00"), None),
        ("o3", "canceled", 0, 0, None, Decimal("80.00"), None, None),
        ("o4", "delivered", 2, 2, Decimal("66.10"), Decimal("73.10"), Decimal("7.00"), True),
    ]
    assert query("select status from ops.pipeline_run") == [("succeeded",)]


def test_an_earlier_day_does_not_see_the_future(database, files, query):
    run(database, files.folder, date(2018, 1, 6), check_olist_totals=False)
    # o1 is delivered on the 10th, and o3 and o4 are not placed yet.
    assert query(
        "select order_id, order_status, delivered_at from marts.fct_orders order by order_id"
    ) == [("o1", "shipped", None), ("o2", "shipped", None)]
    assert query("select sum(payment_value) from marts.fct_payments") == [(Decimal("77.20"),)]


def test_payment_of_an_unknown_order_fails_the_run(database, files, query):
    files.write("order_payments", [*ROWS["order_payments"], ["ghost", "1", "boleto", "1", "9.00"]])
    with pytest.raises(DbtFailed):
        run(database, files.folder, DATA_END_DATE, check_olist_totals=False)
    assert query("select status from ops.pipeline_run") == [("failed",)]


def test_repeated_payment_row_fails_the_run(database, files, query):
    files.write("order_payments", [*ROWS["order_payments"], ROWS["order_payments"][0]])
    with pytest.raises(DbtFailed):
        run(database, files.folder, DATA_END_DATE, check_olist_totals=False)
