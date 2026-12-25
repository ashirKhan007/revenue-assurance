-- A clear rise that is not only the whole market slowing down. Not a forecast: over twelve
-- month ends, 4 of 13 flagged sellers were still well above their old rate a month later.
select
    'R6' as rule_id,
    'seller' as entity_type,
    seller_id as entity_id,
    'operational_risk' as class,
    'medium' as severity,
    'late handovers rose by 10 points or more beyond the market, more than chance explains'
        as severity_reason,
    null::numeric(12, 2) as amount_brl,
    jsonb_build_object(
        'recent_late_rate', round(recent_rate, 4),
        'earlier_late_rate', round(earlier_rate, 4),
        'market_change', round(market_change, 4),
        'recent_orders', recent_orders,
        'recent_late', recent_late,
        'earlier_orders', earlier_orders,
        'earlier_late', earlier_late
    ) as evidence
from {{ ref('fct_seller_handoff') }}
where has_enough_orders
    and change_score >= 3
    and recent_rate - earlier_rate - market_change >= 0.10
