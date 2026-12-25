select
    {{ clean('order_id') }} as order_id,
    {{ clean('order_item_id') }}::integer as order_item_id,
    {{ clean('product_id') }} as product_id,
    {{ clean('seller_id') }} as seller_id,
    {{ clean('shipping_limit_date') }}::timestamp as shipping_limit_at,
    {{ clean('price') }}::numeric(12, 2) as price,
    {{ clean('freight_value') }}::numeric(12, 2) as freight_value
from {{ source('raw', 'order_items') }}
where {{ current_batch('order_items') }}
