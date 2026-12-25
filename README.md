# Marketplace revenue assurance

A marketplace takes money for an order and relies on someone else to ship it. This project
finds the orders where the two sides do not add up, so a finance team knows what to check
first. It runs on the public [Olist dataset](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce):
about 100,000 real Brazilian orders from 2016 to 2018.

Each problem becomes a case with its evidence, amount and severity. A person investigates it,
writes a note and closes it, and the decision survives the next run.

![The list of cases, most severe first](docs/exception-center.png)

![One case: why it was raised, the evidence, and the decision form](docs/case.png)

## What the data says

| Finding | Orders | Amount |
| --- | --- | --- |
| Paid, then canceled | 622 | R$143,255.60 |
| Paid, then unavailable | 609 | R$126,479.51 |
| Paid, and 30 or more days past the promised date with no delivery recorded | 1,728 | R$316,599.95 |
| **Potential exposure, each order once** | **2,959** | **R$586,335.06** |

That is 3.66% of all payments. It is money to check, **not a proven loss**: the dataset has no
refund records. Payments themselves are in good order: 99.75% match their order within R$1.

## Run it

You need Docker.

```sh
cp .env.example .env      # then set POSTGRES_PASSWORD in it
docker compose run --build --rm pipeline
docker compose up --build -d dashboard
```

The first command downloads the dataset from Kaggle, checks and loads nine files, builds the
tables, runs every check and updates the cases. The second opens the screen on
<http://localhost:8501>. Run the pipeline again and it skips files that did not change.

Build the tables as they looked on an earlier day. Cases are never taken back in time:

```sh
docker compose run --rm pipeline run --as-of 2017-12-31
```

### Replay a week, day by day

One run looks at one day. Airflow can play a past week as if each day were today, so cases open,
change and close the way they would in daily use. It has a database of its own, so it never
touches the cases above. It needs about 2.5 GB of free memory.

```sh
docker compose --profile airflow up --build -d --wait airflow
docker compose exec airflow airflow dags unpause daily_revenue_assurance
```

Watch it on <http://localhost:8080>. To see its cases on the screen:
`DASHBOARD_DB=revenue_replay docker compose up -d dashboard`

## How it works

```
CSV files -> raw -> staging -> intermediate -> marts
             text    types      one row        facts and
                                per order      dimensions
```

| Schema | Holds | Written by |
| --- | --- | --- |
| `raw` | The files as text, every loaded version kept | Python |
| `staging` | Correct types, latest version only, nothing after the chosen day | dbt |
| `intermediate` | Items and payments, each summed to one row per order | dbt |
| `marts` | `fct_orders`, `fct_order_items`, `fct_payments`, three dimensions, `detected_exceptions` | dbt |
| `ops` | Cases, every change to them, and a log of loads and runs | Python, and people through the screen |

## The rules

| Rule | Finds | Class | Cases |
| --- | --- | --- | --- |
| R1 | Paid, then canceled | Potential exposure | 622 |
| R2 | Paid, then unavailable | Potential exposure | 609 |
| R3 | Paid, past the promised date, no delivery recorded | Operational risk, potential exposure after 30 days | 1 + 1,728 |
| R4 | Payment and order total differ by more than R$1 | Confirmed discrepancy | 250 |
| R5 | Marked delivered, but the date or the items are missing | Data quality issue | 8 |
| R6 | Seller hands parcels to the carrier late far more often than before | Operational risk | 0 on the last day, 2 on 2018-07-31 |

There is no hidden score. Each case says in words why it has its severity, and possible reasons
are listed as possible, not as the cause.

R6 compares the seller's last 30 days with the 90 days before. It needs at least 20 and 30 orders, a
rise of 10 points or more beyond the whole market, and a rise that chance hardly explains (z score of
3). Tried on twelve past month ends, it flagged 16 sellers. In the next month they were late on 17% of
orders, against 7% for the market, but only 4 of the 13 with enough orders to judge were still well
above their old rate. So it is a reason to call the seller, not a forecast. Such
cases also come and go: in the replayed week four opened and two of them closed by themselves.

![A seller case from the replayed week](docs/seller-case.png)

## Decisions, and why

- **Items and payments never join directly.** An order can have several of each. Joining them
  repeats every payment once per item and turns R$16.0M of payments into R$20.3M.
- **An order with no items has no expected total.** It is null, not zero. Zero would report 775
  payment mismatches that do not exist.
- **Late is decided by the day.** The promised date is stored as midnight, so comparing times
  would wrongly mark 1,292 orders as late.
- **All files load in one transaction.** If the process dies halfway, no half-loaded data stays.
- **Earlier days do not see the future.** The source only has each order's final status. For an
  earlier day the status is worked out from the dates known by then.
- **An overdue order is a risk first, exposure later.** Of the orders still open one day after the
  promised date, 69% arrived later. After 30 days it was 11.5%.
- **Decisions live outside dbt.** dbt rebuilds its tables on every run and would erase them.
- **A closed case opens again only for a reason:** the problem changed, or it went away and came
  back. "False positive" and "Accepted" open again only if the problem changed.
- **A sudden drop stops the update.** If a rule finds less than half of its known cases, the rule or
  the load is probably broken, so no case is closed until a person agrees with `--accept-drop`.
- **Airflow is optional and kept apart.** One command does the same work, so a tool for schedules is
  only added where there are several days to run. A failed day is tried three times, then the later
  days wait for it, so no day is skipped.
- **Marts are rebuilt in full.** It takes seconds at this size, and it is easier to trust than
  incremental updates.

## How it is tested

- **700 faults were planted in a copy of the data.** 600 were caught, with no false alarm on any
  other order. The other 100 were changes of R$1 or less, which the rules ignore on purpose. The
  rules and the faults were written by the same hand, so this shows that the rules do what they
  claim, not that they catch every real problem.

  | Planted fault | Planted | Caught |
  | --- | --- | --- |
  | Payment missing | 100 | 100 |
  | Payment recorded twice | 100 | 100 |
  | Payment amount changed by more than R$1 | 100 | 100 |
  | Payment amount changed by R$1 or less | 100 | 0 |
  | One item of several missing | 100 | 100 |
  | All items missing | 100 | 100 |
  | Delivery date missing | 100 | 100 |

- Totals, and the cases of each rule and severity, must equal numbers worked out
  separately from the CSV files with pandas: to the cent for money, and exactly for counts.
- The replay is checked the same way on earlier days, for overdue orders and for sellers.
- Broken files are loaded on purpose: missing column, swapped columns, broken row, repeated
  payment, payment for an unknown order.
- Three mistakes were put into the SQL by hand (the direct join, comparing times, zero instead of
  null). The tests caught each one. A load killed halfway left no rows, and the next run recovered.
- The database was stopped during a replay. After a short stop the retry recovered. After a long one
  the day failed and the later days waited; running that day again let the rest finish.

Run the tests against any Postgres. They make and delete their own database:

```sh
docker compose up -d --wait db
pip install -r requirements.txt && pip install -r requirements-dev.in
POSTGRES_PASSWORD=... pytest
docker compose run --rm pipeline fault-test
```

## Limits

- The dataset has no refunds, costs, commissions or payment dates, so this project does not
  report profit or loss.
- It does not say when an order was canceled. Canceled and unavailable orders are only known on
  the last day.
- The screen has no login. It is meant for one computer, and the name on a decision is only what
  the person typed.
- The Airflow setup is for one computer and has no login. It is not a production setup.
- Reviews and geolocation are loaded but not used yet.

## Credits

Data: Brazilian E-Commerce Public Dataset by Olist, [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/).
The files are downloaded, not stored here. Built with AI-assisted development.
