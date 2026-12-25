select
    {{ clean('order_id') }} as order_id,
    {{ clean('payment_sequential') }}::integer as payment_sequential,
    {{ clean('payment_type') }} as payment_type,
    {{ clean('payment_installments') }}::integer as installments,
    {{ clean('payment_value') }}::numeric(12, 2) as payment_value
from {{ source('raw', 'order_payments') }}
where {{ current_batch('order_payments') }}
