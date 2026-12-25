select
    products.product_id,
    products.category_pt,
    -- Null when the source has no translation.
    translation.category_en,
    products.weight_g
from {{ ref('stg_products') }} as products
left join {{ ref('stg_category_translation') }} as translation using (category_pt)
