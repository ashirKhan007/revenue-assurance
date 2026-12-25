from datetime import date, timedelta

import psycopg
import pytest

from revenue_assurance import cases
from revenue_assurance.cases import ChangeRefused, SyncRefused, change_status, sync

DAY = date(2018, 10, 17)


@pytest.fixture
def detect(database):
    """Stands in for dbt: sets what the rules find."""

    def replace(found):
        with psycopg.connect(**database.connect_args()) as conn:
            conn.execute("create schema if not exists marts")
            conn.execute("drop table if exists marts.detected_exceptions")
            conn.execute(
                "create table marts.detected_exceptions (fingerprint text, rule_id text, "
                "rule_version integer, entity_type text, entity_id text, class text, "
                "severity text, "
                "severity_reason text, amount_brl numeric(12, 2), evidence jsonb, "
                "material_key text)"
            )
            for order, key in found.items():
                conn.execute(
                    "insert into marts.detected_exceptions values "
                    "(%s, 'R1', 1, 'order', %s, 'potential_exposure', 'low', 'why', 10, '{}', %s)",
                    (f"R1:{order}", order, key),
                )

    return replace


@pytest.fixture
def decide(database, query):
    def change(order, to_status, note="checked"):
        case_id, status = query(
            f"select case_id, status from ops.exception_case where entity_id = '{order}'"
        )[0]
        with psycopg.connect(**database.connect_args()) as conn:
            change_status(conn, case_id, status, to_status, note, "Sana")

    return change


@pytest.fixture
def status(query):
    return lambda order: query(
        f"select status from ops.exception_case where entity_id = '{order}'"
    )[0][0]


def test_running_twice_adds_nothing(database, detect, query):
    detect({"a": "1", "b": "1"})
    assert sync(database, DAY) == {"new": 2, "reopened": 0, "auto-resolved": 0}
    assert sync(database, DAY) == {"new": 0, "reopened": 0, "auto-resolved": 0}
    assert query("select count(*) from ops.case_event") == [(2,)]


@pytest.mark.parametrize("closed", cases.CLOSED_BY_PERSON)
def test_a_decision_survives_the_next_run(database, detect, decide, status, closed):
    detect({"a": "1"})
    sync(database, DAY)
    decide("a", closed)
    sync(database, DAY + timedelta(days=1))
    assert status("a") == closed


@pytest.mark.parametrize("closed", cases.CLOSED_BY_PERSON)
def test_a_changed_problem_opens_the_case_again(database, detect, decide, status, closed):
    detect({"a": "1"})
    sync(database, DAY)
    decide("a", closed)
    detect({"a": "2"})
    assert sync(database, DAY)["reopened"] == 1
    assert status("a") == "Reopened"


@pytest.mark.parametrize(
    ("closed", "after"),
    [("Resolved", "Reopened"), ("False positive", "False positive"), ("Accepted", "Accepted")],
)
def test_when_the_same_problem_comes_back(database, detect, decide, status, closed, after):
    detect({"a": "1"})
    sync(database, DAY)
    decide("a", closed)
    detect({})
    sync(database, DAY)
    assert status("a") == closed
    detect({"a": "1"})
    sync(database, DAY)
    assert status("a") == after


def test_problem_that_goes_away_and_returns(database, detect, query, status):
    detect({"a": "1"})
    sync(database, DAY)
    detect({})
    assert sync(database, DAY)["auto-resolved"] == 1
    assert status("a") == "Auto-resolved"
    detect({"a": "1"})
    sync(database, DAY)
    assert query("select from_status, to_status from ops.case_event order by event_id") == [
        (None, "New"),
        ("New", "Auto-resolved"),
        ("Auto-resolved", "Reopened"),
    ]


def test_sudden_drop_touches_no_case(database, detect, query):
    detect({str(n): "1" for n in range(10)})
    sync(database, DAY)
    detect({"0": "1"})
    with pytest.raises(SyncRefused, match="R1: 1 of 10"):
        sync(database, DAY)
    assert query("select distinct status from ops.exception_case") == [("New",)]
    assert sync(database, DAY, accept_drop=True)["auto-resolved"] == 9


def test_an_earlier_day_leaves_the_cases_alone(database, detect, status):
    detect({"a": "1"})
    sync(database, DAY)
    detect({})
    assert sync(database, DAY - timedelta(days=1)) == {}
    assert status("a") == "New"


def test_closing_needs_a_note_and_a_name(database, detect, decide, query):
    detect({"a": "1"})
    sync(database, DAY)
    with pytest.raises(ChangeRefused, match="note"):
        decide("a", "Resolved", note="  ")
    decide("a", "Investigating", note="")
    with psycopg.connect(**database.connect_args()) as conn:
        with pytest.raises(ChangeRefused, match="name"):
            change_status(conn, 1, "Investigating", "Resolved", "done", " ")
        with pytest.raises(ChangeRefused, match="cannot go"):
            change_status(conn, 1, "Investigating", "New", "back", "Sana")
    assert query("select status from ops.exception_case") == [("Investigating",)]


def test_two_people_cannot_overwrite_each_other(database, detect, query):
    detect({"a": "1"})
    sync(database, DAY)
    with psycopg.connect(**database.connect_args()) as conn:
        change_status(conn, 1, "New", "Resolved", "refund found", "Sana")
        with pytest.raises(ChangeRefused, match="someone changed"):
            change_status(conn, 1, "New", "Accepted", "fine", "Ali")
    assert query("select actor, note from ops.case_event where to_status <> 'New'") == [
        ("Sana", "refund found")
    ]
