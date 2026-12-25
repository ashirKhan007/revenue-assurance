"""Checks on the real dataset. Run with OLIST_DIR set to the folder of source files.

The expected numbers were worked out from the CSV files with pandas, apart from this code.
"""

import os
from datetime import date
from pathlib import Path

import pytest

from revenue_assurance.pipeline import DATA_END_DATE, dbt_build, run

pytestmark = pytest.mark.skipif("OLIST_DIR" not in os.environ, reason="OLIST_DIR is not set")

OVERDUE = """
    select count(*), round(sum(paid_total))::int
    from marts.fct_orders
    where delivered_at is null and days_past_estimate > 0 and paid_total > 0
"""


def test_known_totals_and_replay(database, query):
    folder = Path(os.environ["OLIST_DIR"])
    # Runs known_olist_totals, which covers the last day.
    run(database, folder, DATA_END_DATE, check_olist_totals=True)
    # Sellers judged, and sellers flagged for shipping later than before.
    for as_of, expected in {date(2017, 11, 30): (55, 6), date(2018, 7, 31): (48, 2)}.items():
        dbt_build(database, as_of, check_olist_totals=False)
        assert query(
            "select (select count(*) from marts.fct_seller_handoff where has_enough_orders), "
            "count(*) from marts.detected_exceptions where rule_id = 'R6'"
        ) == [expected]
    for as_of, expected in {
        date(2017, 12, 31): (1940, 369617),
        date(2018, 3, 31): (2800, 518961),
    }.items():
        dbt_build(database, as_of, check_olist_totals=False)
        assert query(OVERDUE) == [expected]
