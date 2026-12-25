select
    order_id,
    count(*)::integer as payment_count,
    sum(payment_value)::numeric(12, 2) as paid_total,
    max(installments) as max_installments
from {{ ref('stg_order_payments') }}
group by order_id
