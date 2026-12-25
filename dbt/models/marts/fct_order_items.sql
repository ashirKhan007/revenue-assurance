select
    items.order_id,
    items.order_item_id,
    items.product_id,
    items.seller_id,
    items.shipping_limit_at,
    items.price,
    items.freight_value
from {{ ref('stg_order_items') }} as items
-- Keeps out items of orders placed after the as_of day.
where exists (
    select 1 from {{ ref('stg_orders') }} as orders where orders.order_id = items.order_id
)
