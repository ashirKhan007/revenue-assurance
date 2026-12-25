-- The order table must add up to the item and payment tables, to the cent.
-- This is the test that fails if someone joins items and payments directly.
with orders as (
    select
        sum(items_total) as items, sum(freight_total) as freight, sum(paid_total) as paid
    from {{ ref('fct_orders') }}
),

items as (
    select sum(price) as items, sum(freight_value) as freight from {{ ref('fct_order_items') }}
),

payments as (
    select sum(payment_value) as paid from {{ ref('fct_payments') }}
)

select orders.*
from orders cross join items cross join payments
where orders.items is distinct from items.items
    or orders.freight is distinct from items.freight
    or orders.paid is distinct from payments.paid
