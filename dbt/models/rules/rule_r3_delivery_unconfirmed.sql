with overdue as (

    select
        *,
        days_past_estimate >= {{ var('exposure_after_days') }} as is_exposure
    from {{ ref('fct_orders') }}
    where order_status not in ('delivered', 'canceled', 'unavailable')
        and delivered_at is null
        and days_past_estimate > 0
        and paid_total > 0

)

select
    'R3' as rule_id,
    'order' as entity_type,
    order_id as entity_id,
    case when is_exposure then 'potential_exposure' else 'operational_risk' end as class,
    case when is_exposure then {{ exposure_severity('paid_total') }} else 'low' end as severity,
    case
        when is_exposure then {{ exposure_severity_reason('paid_total') }}
        else 'less than {{ var("exposure_after_days") }} days late, many of these still arrive'
    end as severity_reason,
    paid_total as amount_brl,
    jsonb_build_object(
        'order_status', order_status,
        'paid_total', paid_total,
        'purchased_on', purchased_at::date,
        'handed_to_carrier_on', handed_to_carrier_at::date,
        'estimated_delivery_date', estimated_delivery_date,
        'delivered_on', null,
        'days_past_estimate', days_past_estimate,
        'counts_as_exposure_after_days', {{ var('exposure_after_days') }}
    ) as evidence
from overdue
