with card_only as (

    select order_id, bool_and(payment_type = 'credit_card') as is_card_only
    from {{ ref('fct_payments') }}
    group by order_id

),

compared as (

    select
        orders.*,
        -- An order with items and no payment at all is the largest mismatch there is.
        -- fct_orders leaves its difference null, so it is worked out here.
        orders.paid_total - orders.expected_total as difference,
        coalesce(card_only.is_card_only, false) and orders.max_installments > 1
            as is_card_in_installments
    from {{ ref('fct_orders') }} as orders
    left join card_only using (order_id)
    where orders.expected_total is not null

),

judged as (

    select *, is_card_in_installments and difference > 0 as looks_like_installment_charge
    from compared
    where abs(difference) > {{ var('payment_tolerance') }}

)

select
    'R4' as rule_id,
    'order' as entity_type,
    order_id as entity_id,
    'confirmed_discrepancy' as class,
    case
        when looks_like_installment_charge then 'low'
        when abs(difference) > 10 then 'medium'
        else 'low'
    end as severity,
    case
        when looks_like_installment_charge
            then 'paid more by card in installments, which fits an installment charge'
        when abs(difference) > 10 then 'the difference is more than R$10'
        else 'the difference is R$10 or less'
    end as severity_reason,
    abs(difference)::numeric(12, 2) as amount_brl,
    jsonb_build_object(
        'order_status', order_status,
        'paid_total', paid_total,
        'expected_total', expected_total,
        'items_total', items_total,
        'freight_total', freight_total,
        'difference', difference,
        'payment_count', payment_count,
        'max_installments', max_installments,
        'tolerance', {{ var('payment_tolerance') }},
        'looks_like_installment_charge', looks_like_installment_charge
    ) as evidence
from judged
