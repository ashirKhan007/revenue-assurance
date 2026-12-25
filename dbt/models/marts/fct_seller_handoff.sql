with counted as (

    select
        seller_id,
        deadline > date '{{ var("as_of_date") }}' - 30 as is_recent,
        is_late
    from {{ ref('int_seller_handoffs') }}
    where deadline > date '{{ var("as_of_date") }}' - 120

),

market as (

    select
        avg(is_late::integer) filter (where is_recent)
        - avg(is_late::integer) filter (where not is_recent) as market_change
    from counted

),

sellers as (

    select
        seller_id,
        (count(*) filter (where is_recent))::integer as recent_orders,
        (count(*) filter (where is_recent and is_late))::integer as recent_late,
        (count(*) filter (where not is_recent))::integer as earlier_orders,
        (count(*) filter (where not is_recent and is_late))::integer as earlier_late
    from counted
    group by seller_id

),

rates as (

    select
        *,
        recent_late::numeric / nullif(recent_orders, 0) as recent_rate,
        earlier_late::numeric / nullif(earlier_orders, 0) as earlier_rate,
        (recent_late + earlier_late)::numeric / (recent_orders + earlier_orders) as pooled_rate,
        recent_orders >= {{ var('seller_min_recent_orders') }}
        and earlier_orders >= {{ var('seller_min_earlier_orders') }} as has_enough_orders
    from sellers

)

select
    rates.seller_id,
    rates.recent_orders,
    rates.recent_late,
    rates.earlier_orders,
    rates.earlier_late,
    rates.recent_rate,
    rates.earlier_rate,
    market.market_change,
    rates.has_enough_orders,
    -- Two-proportion z score.
    case when rates.has_enough_orders then
        (rates.recent_rate - rates.earlier_rate) / nullif(sqrt(
            rates.pooled_rate * (1 - rates.pooled_rate)
            * (1.0 / rates.recent_orders + 1.0 / rates.earlier_orders)
        ), 0)
    end as change_score
from rates cross join market
