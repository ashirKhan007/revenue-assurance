-- One row per order. Items and payments are summed apart, because joining the two
-- tables directly repeats every payment once per item.
select
    order_id,
    count(*)::integer as item_count,
    count(distinct seller_id)::integer as seller_count,
    sum(price)::numeric(12, 2) as items_total,
    sum(freight_value)::numeric(12, 2) as freight_total
from {{ ref('stg_order_items') }}
group by order_id
