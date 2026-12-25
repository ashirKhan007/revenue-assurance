"""One run per day of the past: load, build, test, update the cases.

Each run sees only what was known at the end of its day. A day waits for the day before it, so
a failure stops the days after it and the cases never skip a day.
"""

from datetime import datetime, timedelta

from airflow.providers.standard.operators.bash import BashOperator
from airflow.sdk import DAG

PIPELINE = (
    "cd /opt/pipeline && PYTHONPATH=src venv/bin/python -m revenue_assurance "
    "--data-dir /opt/airflow/state/data"
)

# A busy week. Any days up to 2018-10-17 work, as long as the cases start empty or earlier.
FIRST_DAY = datetime(2018, 7, 25)
LAST_DAY = datetime(2018, 7, 31)

with DAG(
    dag_id="daily_revenue_assurance",
    description=__doc__.splitlines()[0],
    schedule="@daily",
    start_date=FIRST_DAY,
    end_date=LAST_DAY,
    catchup=True,
    # The order comes from the two rules below. With one slot, the day after a failed day would
    # hold it while waiting, and the failed day could never be run again.
    max_active_runs=(LAST_DAY - FIRST_DAY).days + 1,
    default_args={
        # A step waits for the same step, and the step after it, of the day before.
        "depends_on_past": True,
        "wait_for_downstream": True,
        "retries": 2,
        "retry_delay": timedelta(seconds=30),
        "execution_timeout": timedelta(minutes=15),
    },
) as dag:
    steps = [
        BashOperator(
            task_id="prepare", bash_command=f"{PIPELINE} create-database && {PIPELINE} download"
        ),
        BashOperator(task_id="load", bash_command=f"{PIPELINE} ingest"),
        BashOperator(
            task_id="build_and_test", bash_command=f"{PIPELINE} build --as-of {{{{ ds }}}}"
        ),
        BashOperator(task_id="update_cases", bash_command=f"{PIPELINE} cases --as-of {{{{ ds }}}}"),
    ]
    for before, after in zip(steps, steps[1:], strict=False):
        before >> after
