# Marketplace revenue assurance

A marketplace takes money for an order and relies on someone else to ship it. This project
finds the orders where the two sides do not add up, so a finance team knows what to check
first. It runs on the public [Olist dataset](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce):
about 100,000 real Brazilian orders from 2016 to 2018.

**Status: the data foundation is done. The exception rules and the review screen are not
built yet.**

## What the data says

| Finding | Value |
| --- | --- |
| Orders where payment and order total agree within R$1 | 98,416 of 98,665 (99.75%) |
| Paid orders that ended canceled, unavailable, or open past the promised date | 2,960 |
| Money in those orders | R$586,410, 3.66% of all payments |

That R$586,410 is money to check, **not a proven loss**. The dataset has no refund records.

## Run it

You need Docker.

```sh
cp .env.example .env      # then set POSTGRES_PASSWORD in it
docker compose run --rm pipeline
```

This downloads the dataset from Kaggle, checks and loads nine files, builds the tables and
runs every test. A first run took about 90 seconds, image build included, on a 4-core cloud
machine. Run it again and it skips files that did not change.

See the marketplace as it looked on an earlier day:

```sh
docker compose run --rm pipeline run --as-of 2017-12-31
```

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
| `marts` | `fct_orders`, `fct_order_items`, `fct_payments`, `dim_customer`, `dim_seller`, `dim_product` | dbt |
| `ops` | A log of every load and every run | Python |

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
- **Marts are rebuilt in full.** It takes seconds at this size, and it is easier to trust than
  incremental updates.

## How it is tested

- Totals in the tables must equal numbers worked out separately from the CSV files with pandas:
  to the cent for money, and exactly for counts.
- The replay is checked the same way on two earlier days.
- Broken files are loaded on purpose: missing column, swapped columns, broken row, repeated
  payment, payment for an unknown order.
- Three mistakes were put into the SQL by hand (the direct join, comparing times, zero instead of
  null). The tests caught each one. A load killed halfway left no rows, and the next run recovered.

Run the tests against any Postgres. They use their own database, `revenue_test`:

```sh
docker compose up -d --wait db
pip install -r requirements.txt && pip install -r requirements-dev.in
POSTGRES_PASSWORD=... pytest
OLIST_DIR=data POSTGRES_PASSWORD=... pytest tests/test_olist.py   # with the real files in data/
```

## Limits

- The dataset has no refunds, costs, commissions or payment dates, so this project does not
  report profit or loss.
- It does not say when an order was canceled. Canceled and unavailable orders are only known on
  the last day.
- Reviews and geolocation are loaded but not used yet.

## Credits

Data: Brazilian E-Commerce Public Dataset by Olist, [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/).
The files are downloaded, not stored here. Built with AI-assisted development.
