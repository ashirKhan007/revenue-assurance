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


def test_rules_and_cases_from_small_files(database, files, query):
    # Take the payment of o2 away. The other orders keep the problems they already have.
    files.write("order_payments", [r for r in ROWS["order_payments"] if r[0] != "o2"])
    run(database, files.folder, DATA_END_DATE, check_olist_totals=False)
    assert query(
        "select fingerprint, class, severity, amount_brl, status "
        "from ops.exception_case order by fingerprint"
    ) == [
        ("R1:o3", "potential_exposure", "low", Decimal("80.00"), "New"),
        ("R4:o2", "confirmed_discrepancy", "medium", Decimal("55.00"), "New"),
        # Card plus voucher, so the installment explanation does not apply.
        ("R4:o4", "confirmed_discrepancy", "low", Decimal("7.00"), "New"),
    ]


@pytest.mark.parametrize(
    ("as_of", "kind"),
    [(date(2018, 2, 18), "operational_risk"), (date(2018, 2, 19), "potential_exposure")],
)
def test_overdue_order_becomes_exposure_after_30_days(database, files, query, as_of, kind):
    # o2 was promised for 20 January.
    run(database, files.folder, as_of, check_olist_totals=False)
    assert query("select class from marts.detected_exceptions where entity_id = 'o2'") == [(kind,)]


def test_failed_build_leaves_cases_alone(database, files, query):
    run(database, files.folder, DATA_END_DATE, check_olist_totals=False)
    before = query("select * from ops.exception_case order by case_id")
    files.write("order_payments", [*ROWS["order_payments"], ["ghost", "1", "boleto", "1", "9.00"]])
    with pytest.raises(DbtFailed):
        run(database, files.folder, DATA_END_DATE, check_olist_totals=False)
    assert query("select * from ops.exception_case order by case_id") == before


def test_seller_who_starts_shipping_late_is_flagged(database, files, query):
    # 40 earlier orders on time. Of 25 recent ones, s1 ships 10 late and s2 none.
    orders, items = [], []
    for seller in ("s1", "s2"):
        for n in range(65):
            recent = n >= 40
            late = seller == "s1" and 40 <= n < 50
            order = f"{seller}-{n}"
            deadline = "2018-06-20 00:00:00" if recent else "2018-04-20 00:00:00"
            handed = ("2018-06-25" if late else "2018-04-19") + " 09:00:00"
            orders.append(
                [order, "c1", "shipped", "2018-04-01 10:00:00", "2018-04-01 11:00:00", handed]
                + ["", "2018-08-01 00:00:00"]
            )
            items.append([order, "1", "p1", seller, deadline, "10.00", "1.00"])
    files.write("orders", orders)
    files.write("order_items", items)
    files.write("order_payments", [[o[0], "1", "boleto", "1", "11.00"] for o in orders])
    run(database, files.folder, date(2018, 6, 30), check_olist_totals=False)
    assert query("select entity_type, entity_id, rule_id from marts.detected_exceptions") == [
        ("seller", "s1", "R6")
    ]
    assert query(
        "select recent_late, recent_orders, earlier_late, earlier_orders "
        "from marts.fct_seller_handoff where seller_id = 's1'"
    ) == [(10, 25, 0, 40)]
