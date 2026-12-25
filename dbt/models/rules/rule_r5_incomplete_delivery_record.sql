select
    'R5' as rule_id,
    'order' as entity_type,
    order_id as entity_id,
    'data_quality_issue' as class,
    'low' as severity,
    concat_ws(
        ' and ',
        case when delivered_at is null then 'the delivery date is missing' end,
        case when item_count = 0 then 'the order has no items' end
    ) as severity_reason,
    null::numeric(12, 2) as amount_brl,
    jsonb_build_object(
        'order_status', order_status,
        'handed_to_carrier_on', handed_to_carrier_at::date,
        'estimated_delivery_date', estimated_delivery_date,
        'delivered_on', delivered_at::date,
        'item_count', item_count,
        'paid_total', paid_total
    ) as evidence
from {{ ref('fct_orders') }}
where order_status = 'delivered' and (delivered_at is null or item_count = 0)
