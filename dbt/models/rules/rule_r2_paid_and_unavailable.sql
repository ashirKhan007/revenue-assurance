select
    'R2' as rule_id,
    'order' as entity_type,
    order_id as entity_id,
    'potential_exposure' as class,
    {{ exposure_severity('paid_total') }} as severity,
    {{ exposure_severity_reason('paid_total') }} as severity_reason,
    paid_total as amount_brl,
    jsonb_build_object(
        'order_status', order_status,
        'paid_total', paid_total,
        'expected_total', expected_total,
        'purchased_on', purchased_at::date,
        'handed_to_carrier_on', handed_to_carrier_at::date,
        'delivered_on', delivered_at::date
    ) as evidence
from {{ ref('fct_orders') }}
where order_status = 'unavailable' and paid_total > 0
