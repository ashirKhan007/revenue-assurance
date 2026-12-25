"""Cases: what the rules found, plus what people decided about it.

dbt rebuilds detected_exceptions on every run, so decisions cannot live there. They live in
ops.exception_case, and every change of status is written to ops.case_event.
"""

import logging
from datetime import date

import psycopg

from revenue_assurance.config import Database

log = logging.getLogger(__name__)

NEW = "New"
INVESTIGATING = "Investigating"
REOPENED = "Reopened"
RESOLVED = "Resolved"
FALSE_POSITIVE = "False positive"
ACCEPTED = "Accepted"
AUTO_RESOLVED = "Auto-resolved"

OPEN = (NEW, INVESTIGATING, REOPENED)
CLOSED_BY_PERSON = (RESOLVED, FALSE_POSITIVE, ACCEPTED)
CLOSED = (*CLOSED_BY_PERSON, AUTO_RESOLVED)
STATUSES = (*OPEN, *CLOSED)
SYSTEM = "system"

# A rule that suddenly finds less than half of its known orders is more likely broken than cured.
# Seller cases are left out: there are few of them, and they come and go.
DROP_CHECK_FROM = 5

DDL = f"""
create table if not exists ops.exception_case (
    case_id bigint generated always as identity primary key,
    fingerprint text not null unique,
    rule_id text not null,
    rule_version integer not null,
    entity_type text not null check (entity_type in ('order', 'seller')),
    entity_id text not null,
    class text not null,
    severity text not null check (severity in ('high', 'medium', 'low')),
    severity_reason text not null,
    amount_brl numeric(12, 2),
    evidence jsonb not null,
    material_key text not null,
    status text not null check (status in ({", ".join(f"'{s}'" for s in STATUSES)})),
    is_present boolean not null,
    first_seen date not null,
    last_seen date not null
);
create table if not exists ops.case_event (
    event_id bigint generated always as identity primary key,
    case_id bigint not null references ops.exception_case,
    from_status text,
    to_status text not null,
    note text,
    actor text not null,
    as_of_date date not null,
    created_at timestamptz not null default now()
);
create index if not exists case_event_case on ops.case_event (case_id, event_id);
"""


class SyncRefused(Exception):
    """The rules' answer looks wrong, so no case was touched."""


class ChangeRefused(Exception):
    """A person's change is not allowed, or somebody else changed the case first."""


def prepare_schema(conn: psycopg.Connection) -> None:
    conn.execute("create schema if not exists ops")
    conn.execute(DDL)


def sync(database: Database, as_of: date, accept_drop: bool = False) -> dict[str, int]:
    """Bring the cases in line with detected_exceptions, in one transaction."""
    with psycopg.connect(**database.connect_args()) as conn:
        prepare_schema(conn)
        # People can keep reading, but nobody changes a case during the sync.
        conn.execute("lock table ops.exception_case in share row exclusive mode")
        latest = conn.execute("select max(last_seen) from ops.exception_case").fetchone()[0]
        if latest and as_of < latest:
            log.warning("cases already cover %s, so they are not taken back to %s", latest, as_of)
            return {}
        if not accept_drop:
            refuse_sudden_drop(conn)
        counts = apply_detections(conn, as_of)
    log.info("cases: %s", ", ".join(f"{name} {n}" for name, n in counts.items()))
    return counts


def refuse_sudden_drop(conn: psycopg.Connection) -> None:
    dropped = conn.execute(
        """
        select cases.rule_id, count(*), count(found.fingerprint)
        from ops.exception_case as cases
        left join marts.detected_exceptions as found using (fingerprint)
        where cases.is_present and cases.entity_type = 'order'
        group by cases.rule_id
        having count(*) >= %s and count(found.fingerprint) * 2 < count(*)
        order by cases.rule_id
        """,
        (DROP_CHECK_FROM,),
    ).fetchall()
    if dropped:
        detail = "; ".join(
            f"{rule}: {now} of {before} still found" for rule, before, now in dropped
        )
        raise SyncRefused(
            f"too many problems disappeared at once ({detail}). No case was changed. "
            "If this is right, run again with --accept-drop."
        )


def apply_detections(conn: psycopg.Connection, as_of: date) -> dict[str, int]:
    day = {"as_of": as_of, "system": SYSTEM}

    # A closed case opens again when its problem came back, or when the problem changed.
    # "False positive" and "Accepted" are judgements about the problem itself, so those two
    # open again only when it changed.
    reopened = conn.execute(
        """
        with back as (
            update ops.exception_case as cases
            set status = 'Reopened'
            from marts.detected_exceptions as found, ops.exception_case as before
            where found.fingerprint = cases.fingerprint
                and before.case_id = cases.case_id
                and (
                    cases.status = 'Auto-resolved'
                    or (cases.status = 'Resolved' and not cases.is_present)
                    or (
                        cases.status in ('Resolved', 'False positive', 'Accepted')
                        and cases.material_key <> found.material_key
                    )
                )
            returning cases.case_id, before.status as old_status,
                before.material_key <> found.material_key as changed
        )
        insert into ops.case_event (case_id, from_status, to_status, note, actor, as_of_date)
        select case_id, old_status, 'Reopened',
            case when changed then 'The problem changed.' else 'The problem came back.' end,
            %(system)s, %(as_of)s
        from back
        """,
        day,
    ).rowcount

    conn.execute(
        """
        update ops.exception_case as cases
        set rule_version = found.rule_version, class = found.class, severity = found.severity,
            severity_reason = found.severity_reason, amount_brl = found.amount_brl,
            evidence = found.evidence, material_key = found.material_key,
            is_present = true, last_seen = %(as_of)s
        from marts.detected_exceptions as found
        where found.fingerprint = cases.fingerprint
        """,
        day,
    )

    new = conn.execute(
        """
        with added as (
            insert into ops.exception_case (
                fingerprint, rule_id, rule_version, entity_type, entity_id, class,
                severity, severity_reason, amount_brl, evidence, material_key, status,
                is_present, first_seen, last_seen
            )
            select fingerprint, rule_id, rule_version, entity_type, entity_id, class,
                severity, severity_reason, amount_brl, evidence, material_key, 'New', true,
                %(as_of)s, %(as_of)s
            from marts.detected_exceptions
            on conflict (fingerprint) do nothing
            returning case_id
        )
        insert into ops.case_event (case_id, to_status, actor, as_of_date)
        select case_id, 'New', %(system)s, %(as_of)s from added
        """,
        day,
    ).rowcount

    resolved = conn.execute(
        """
        with gone as (
            update ops.exception_case as cases
            set status = 'Auto-resolved'
            from ops.exception_case as before
            where before.case_id = cases.case_id
                and cases.status in ('New', 'Investigating', 'Reopened')
                and not exists (
                    select 1 from marts.detected_exceptions as found
                    where found.fingerprint = cases.fingerprint
                )
            returning cases.case_id, before.status as old_status
        )
        insert into ops.case_event (case_id, from_status, to_status, note, actor, as_of_date)
        select case_id, old_status, 'Auto-resolved', 'The rule no longer finds this problem.',
            %(system)s, %(as_of)s
        from gone
        """,
        day,
    ).rowcount

    conn.execute(
        """
        update ops.exception_case as cases
        set is_present = false
        where is_present and not exists (
            select 1 from marts.detected_exceptions as found
            where found.fingerprint = cases.fingerprint
        )
        """
    )
    return {"new": new, "reopened": reopened, "auto-resolved": resolved}


def next_statuses(status: str) -> tuple[str, ...]:
    if status == INVESTIGATING:
        return CLOSED_BY_PERSON
    if status in OPEN:
        return (INVESTIGATING, *CLOSED_BY_PERSON)
    return (REOPENED,)


def change_status(
    conn: psycopg.Connection, case_id: int, seen_status: str, to_status: str, note: str, actor: str
) -> None:
    """Record a person's decision. seen_status is what their screen showed them."""
    note, actor = note.strip(), actor.strip()
    if to_status not in next_statuses(seen_status):
        raise ChangeRefused(f"a case cannot go from {seen_status} to {to_status}")
    if not actor or actor == SYSTEM:
        raise ChangeRefused("write your name")
    if to_status != INVESTIGATING and not note:
        raise ChangeRefused("write a note that says why")
    with conn.transaction():
        row = conn.execute(
            "update ops.exception_case set status = %s where case_id = %s and status = %s "
            "returning last_seen",
            (to_status, case_id, seen_status),
        ).fetchone()
        if row is None:
            raise ChangeRefused("someone changed this case first, load it again")
        conn.execute(
            "insert into ops.case_event "
            "(case_id, from_status, to_status, note, actor, as_of_date) "
            "values (%s, %s, %s, %s, %s, %s)",
            (case_id, seen_status, to_status, note or None, actor, row[0]),
        )
