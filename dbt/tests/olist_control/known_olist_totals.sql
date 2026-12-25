{{ config(tags=['olist_control']) }}
-- Expected values were worked out from the CSV files with pandas, apart from this project,
-- before these models were written. They hold for Olist version 2 on its last day only.
with actual as (
    select
        count(*) as orders,
        sum(paid_total) as paid,
        sum(items_total) as items,
        sum(freight_total) as freight,
        count(*) filter (where payment_difference is not null) as comparable_orders,
        count(*) filter (where abs(payment_difference) > 1) as mismatched_orders,
        count(*) filter (where delivered_at is not null) as delivered_orders,
        count(*) filter (where is_late) as late_orders,
        count(*) filter (where expected_total is null) as orders_without_items
    from {{ ref('fct_orders') }}
),

compared as (
    select metric, expected, value
    from actual
    cross join lateral (
        values
            ('orders', 99441, orders),
            ('paid', 16008872.12, paid),
            ('items', 13591643.70, items),
            ('freight', 2251909.54, freight),
            ('comparable_orders', 98665, comparable_orders),
            ('mismatched_orders', 249, mismatched_orders),
            ('delivered_orders', 96476, delivered_orders),
            ('late_orders', 6535, late_orders),
            ('orders_without_items', 775, orders_without_items)
    ) as checks (metric, expected, value)
)

select * from compared where value is distinct from expected
