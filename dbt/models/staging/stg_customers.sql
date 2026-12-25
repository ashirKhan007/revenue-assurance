select
    {{ clean('customer_id') }} as customer_id,
    {{ clean('customer_unique_id') }} as customer_unique_id,
    -- Text on purpose: many zip prefixes start with a zero.
    {{ clean('customer_zip_code_prefix') }} as zip_prefix,
    {{ clean('customer_city') }} as city,
    {{ clean('customer_state') }} as state
from {{ source('raw', 'customers') }}
where {{ current_batch('customers') }}
