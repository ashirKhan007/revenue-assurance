select
    {{ clean('product_category_name') }} as category_pt,
    {{ clean('product_category_name_english') }} as category_en
from {{ source('raw', 'category_translation') }}
where {{ current_batch('category_translation') }}
