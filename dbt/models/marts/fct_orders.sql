select
    orders.order_id,
    orders.customer_id,
    orders.order_status,
    orders.purchased_at,
    orders.approved_at,
    orders.handed_to_carrier_at,
    orders.delivered_at,
    orders.estimated_delivery_date,
    coalesce(items.item_count, 0) as item_count,
    coalesce(items.seller_count, 0) as seller_count,
    -- Null when the order has no items: the expected total is unknown, not zero.
    items.items_total,
    items.freight_total,
    (items.items_total + items.freight_total)::numeric(12, 2) as expected_total,
    coalesce(payments.payment_count, 0) as payment_count,
    coalesce(payments.paid_total, 0)::numeric(12, 2) as paid_total,
    -- Null unless both sides exist.
    (payments.paid_total - items.items_total - items.freight_total)::numeric(12, 2)
        as payment_difference,
    payments.max_installments,
    -- Dates, not times: the promise is a day, so any hour of that day is on time.
    orders.delivered_at::date > orders.estimated_delivery_date as is_late,
    greatest(
        coalesce(orders.delivered_at::date, date '{{ var("as_of_date") }}')
        - orders.estimated_delivery_date,
        0
    ) as days_past_estimate
from {{ ref('stg_orders') }} as orders
left join {{ ref('int_order_item_totals') }} as items using (order_id)
left join {{ ref('int_order_payment_totals') }} as payments using (order_id)
