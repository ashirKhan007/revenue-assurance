select
    payments.order_id,
    payments.payment_sequential,
    payments.payment_type,
    payments.installments,
    payments.payment_value
from {{ ref('stg_order_payments') }} as payments
-- The source has no payment date, so a payment counts from its order's purchase day.
where exists (
    select 1 from {{ ref('stg_orders') }} as orders where orders.order_id = payments.order_id
)
