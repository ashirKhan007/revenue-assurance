select
    {{ clean('product_id') }} as product_id,
    {{ clean('product_category_name') }} as category_pt,
    {{ clean('product_weight_g') }}::numeric::integer as weight_g
from {{ source('raw', 'products') }}
where {{ current_batch('products') }}
