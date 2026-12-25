select
    {{ clean('seller_id') }} as seller_id,
    {{ clean('seller_zip_code_prefix') }} as zip_prefix,
    {{ clean('seller_city') }} as city,
    {{ clean('seller_state') }} as state
from {{ source('raw', 'sellers') }}
where {{ current_batch('sellers') }}
