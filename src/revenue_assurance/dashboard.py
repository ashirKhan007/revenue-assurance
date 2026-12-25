"""The Business Exception Center: pick a case, read its evidence, record a decision."""

import psycopg
import streamlit as st
from psycopg.rows import dict_row

from revenue_assurance import cases
from revenue_assurance.config import Database

CLASS_NAMES = {
    "potential_exposure": "Potential exposure",
    "confirmed_discrepancy": "Confirmed discrepancy",
    "operational_risk": "Operational risk",
    "data_quality_issue": "Data quality issue",
}
CLASS_MEANING = {
    "potential_exposure": "Money came in and nothing shows that the order was completed. "
    "This is money to check, not a proven loss.",
    "confirmed_discrepancy": "Two records of the same order do not agree.",
    "operational_risk": "This may become a problem. Many of these solve themselves.",
    "data_quality_issue": "The record itself is wrong or incomplete.",
}
# Order in which the facts are read: what happened, the money, then the dates.
FACTS = [
    "recent_late_rate",
    "earlier_late_rate",
    "market_change",
    "recent_orders",
    "recent_late",
    "earlier_orders",
    "earlier_late",
    "order_status",
    "days_past_estimate",
    "counts_as_exposure_after_days",
    "paid_total",
    "expected_total",
    "difference",
    "tolerance",
    "items_total",
    "freight_total",
    "item_count",
    "payment_count",
    "max_installments",
    "looks_like_installment_charge",
    "purchased_on",
    "handed_to_carrier_on",
    "estimated_delivery_date",
    "delivered_on",
]
MONEY_FACTS = {
    "paid_total",
    "expected_total",
    "difference",
    "tolerance",
    "items_total",
    "freight_total",
}
PERCENT_FACTS = {"recent_late_rate", "earlier_late_rate", "market_change"}
SEVERITIES = ["high", "medium", "low"]
LIST_LIMIT = 500


def query(statement: str, values: dict | None = None) -> list[dict]:
    with psycopg.connect(**Database.from_env().connect_args(), row_factory=dict_row) as conn:
        return conn.execute(statement, values).fetchall()


def money(amount) -> str:
    return "" if amount is None else f"{'-' if amount < 0 else ''}R${abs(amount):,.2f}"


def overview() -> None:
    totals = query(
        """
        select
            count(*) filter (where class = 'potential_exposure') as exposure_cases,
            coalesce(sum(amount_brl) filter (where class = 'potential_exposure'), 0) as exposure,
            count(*) filter (where severity = 'high') as high,
            count(*) as open_cases,
            (select max(last_seen) from ops.exception_case) as as_of
        from ops.exception_case where status = any(%(open)s)
        """,
        {"open": list(cases.OPEN)},
    )[0]
    st.title("Business Exception Center")
    if totals["as_of"] is None:
        st.info("No cases yet. Run the pipeline first.")
        st.stop()
    st.caption(f"Orders as known on {totals['as_of']:%d %B %Y}. Amounts in Brazilian reais.")
    left, middle, right = st.columns(3)
    left.metric(
        "Open potential exposure",
        money(totals["exposure"]),
        help="Money paid for orders with no sign of completion. It is not a proven loss. "
        "Each order counts once.",
    )
    middle.metric("Open cases", f"{totals['open_cases']:,}")
    right.metric("Open and high severity", f"{totals['high']:,}")


def filters() -> dict:
    rules = {r["rule_id"]: r["title"] for r in query("select * from marts.exception_rules")}
    with st.sidebar:
        st.header("Filter")
        entity_id = st.text_input("Order or seller ID", placeholder="Start of the ID").strip()
        status = st.multiselect("Status", cases.STATUSES, default=list(cases.OPEN))
        severity = st.multiselect("Severity", SEVERITIES, format_func=str.capitalize)
        kind = st.multiselect("Class", list(CLASS_NAMES), format_func=CLASS_NAMES.get)
        rule = st.multiselect("Problem", sorted(rules), format_func=rules.get)
    return {
        "entity_id": entity_id.replace("%", "").replace("_", "") + "%",
        "status": status or list(cases.STATUSES),
        "severity": severity or SEVERITIES,
        "class": kind or list(CLASS_NAMES),
        "rule": rule or list(rules),
        "limit": LIST_LIMIT,
    }


def case_list(chosen: dict) -> int | None:
    rows = query(
        """
        select cases.*, rules.title, count(*) over () as matching
        from ops.exception_case as cases
        join marts.exception_rules as rules using (rule_id)
        where status = any(%(status)s) and severity = any(%(severity)s)
            and class = any(%(class)s) and rule_id = any(%(rule)s)
            and entity_id like %(entity_id)s
        order by array_position(array['high', 'medium', 'low'], severity),
            amount_brl desc nulls last, first_seen, case_id
        limit %(limit)s
        """,
        chosen,
    )
    if not rows:
        st.info("No case matches these filters.")
        return None
    matching = rows[0]["matching"]
    shown = f", showing the first {len(rows)}" if matching > len(rows) else ""
    st.subheader("Cases")
    st.caption(f"{matching:,} match{shown}. Most severe first, then largest amount. Select a row.")
    picked = st.dataframe(
        [
            {
                "Case": r["case_id"],
                "Severity": r["severity"].capitalize(),
                "Problem": r["title"],
                "Amount (R$)": None if r["amount_brl"] is None else float(r["amount_brl"]),
                "Status": r["status"],
                "Class": CLASS_NAMES[r["class"]],
                "Order or seller": r["entity_id"],
            }
            for r in rows
        ],
        column_config={"Amount (R$)": st.column_config.NumberColumn(format="%,.2f")},
        hide_index=True,
        height=320,
        on_select="rerun",
        selection_mode="single-row",
        # A new key after each save clears the selection. Otherwise the same row number would
        # point at a different case once the saved one has left the list.
        key=f"cases-{st.session_state.get('saves', 0)}",
    ).selection.rows
    return rows[picked[0]]["case_id"] if picked and picked[0] < len(rows) else None


def evidence_text(name: str, value) -> str:
    if value is None:
        return "not recorded"
    if name in MONEY_FACTS:
        return money(value)
    if name in PERCENT_FACTS:
        return f"{value:.1%}"
    if isinstance(value, bool):
        return "yes" if value else "no"
    return str(value)


def case_detail(case_id: int) -> None:
    found = query(
        "select * from ops.exception_case join marts.exception_rules using (rule_id) "
        "where case_id = %(id)s",
        {"id": case_id},
    )
    if not found:
        return
    case = found[0]
    st.divider()
    st.subheader(f"Case {case_id}: {case['title']}")
    st.write(
        f"**{case['severity'].capitalize()}**, because {case['severity_reason']}. "
        f"**{CLASS_NAMES[case['class']]}**: {CLASS_MEANING[case['class']]}"
    )
    facts = sorted(
        case["evidence"].items(),
        key=lambda fact: FACTS.index(fact[0]) if fact[0] in FACTS else len(FACTS),
    )
    left, right = st.columns([3, 2], gap="large")
    with left:
        st.markdown("**Evidence**")
        st.caption(
            f"{case['entity_type'].capitalize()} {case['entity_id']}. "
            f"Rule {case['rule_id']} v{case['rule_version']}."
        )
        st.table(
            [
                {"Fact": name.replace("_", " ").capitalize(), "Value": evidence_text(name, value)}
                for name, value in facts
            ]
        )
        st.markdown("**Possible reasons** (not proven)")
        for reason in case["possible_reasons"].split(";"):
            st.markdown(f"- {reason.strip().capitalize()}")
        st.markdown(f"**What to do next:** {case['recommended_action']}")
    with right:
        decision(case)
        history(case_id)


def decision(case: dict) -> None:
    st.markdown(f"**Status: {case['status']}**")
    with st.form(f"decision-{case['case_id']}-{case['status']}"):
        to_status = st.selectbox("Change to", cases.next_statuses(case["status"]))
        note = st.text_area("Note", help="Needed for every change except Investigating.")
        actor = st.text_input("Your name", value=st.session_state.get("actor", ""))
        if st.form_submit_button("Save", type="primary"):
            try:
                with psycopg.connect(**Database.from_env().connect_args()) as conn:
                    cases.change_status(
                        conn, case["case_id"], case["status"], to_status, note, actor
                    )
            except cases.ChangeRefused as error:
                st.error(f"Not saved: {error}.")
            else:
                st.session_state["actor"] = actor
                st.session_state["saves"] = st.session_state.get("saves", 0) + 1
                st.session_state["saved"] = f"Case {case['case_id']} is now {to_status}."
                st.rerun()


def history(case_id: int) -> None:
    st.markdown("**History**")
    for event in query(
        "select * from ops.case_event where case_id = %(id)s order by event_id desc",
        {"id": case_id},
    ):
        note = f": {event['note']}" if event["note"] else ""
        # st.text, so a note is shown as typed and never read as Markdown.
        st.text(f"{event['created_at']:%d %b %Y %H:%M}  {event['actor']}")
        st.text(f"{event['to_status']}{note}")


def main() -> None:
    st.set_page_config(page_title="Business Exception Center", layout="wide")
    try:
        overview()
        chosen = filters()
        if saved := st.session_state.pop("saved", None):
            st.success(saved)
        if (picked := case_list(chosen)) is not None:
            st.session_state["open_case"] = picked
        # The open case stays on screen even after a filter or a save takes it off the list.
        if "open_case" in st.session_state:
            case_detail(st.session_state["open_case"])
    except psycopg.errors.UndefinedTable:
        st.info("The tables do not exist yet. Run the pipeline first.")
    except psycopg.OperationalError:
        st.error("The database cannot be reached. Is it running?")


main()
