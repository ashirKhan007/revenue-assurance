-- One row per order whose handover deadline has passed. Orders with several sellers are left
-- out, because the source has one handover date per order and does not say whose it was.
select
    items.order_id,
    min(items.seller_id) as seller_id,
    max(items.shipping_limit_at)::date as deadline,
    -- Not handed over yet is late too.
    coalesce(
        min(orders.handed_to_carrier_at)::date > max(items.shipping_limit_at)::date, true
    ) as is_late
from {{ ref('stg_order_items') }} as items
inner join {{ ref('stg_orders') }} as orders using (order_id)
group by items.order_id
having count(distinct items.seller_id) = 1
    and max(items.shipping_limit_at)::date <= date '{{ var("as_of_date") }}'
