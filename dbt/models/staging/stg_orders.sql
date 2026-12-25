with typed as (

    select
        {{ clean('order_id') }} as order_id,
        {{ clean('customer_id') }} as customer_id,
        {{ clean('order_status') }} as source_status,
        {{ clean('order_purchase_timestamp') }}::timestamp as purchased_at,
        {{ clean('order_approved_at') }}::timestamp as approved_at,
        {{ clean('order_delivered_carrier_date') }}::timestamp as handed_to_carrier_at,
        {{ clean('order_delivered_customer_date') }}::timestamp as delivered_at,
        {{ clean('order_estimated_delivery_date') }}::timestamp::date as estimated_delivery_date
    from {{ source('raw', 'orders') }}
    where {{ current_batch('orders') }}

),

as_known as (

    select
        order_id,
        customer_id,
        source_status,
        purchased_at,
        {{ known_by_as_of('approved_at') }} as approved_at,
        {{ known_by_as_of('handed_to_carrier_at') }} as handed_to_carrier_at,
        {{ known_by_as_of('delivered_at') }} as delivered_at,
        estimated_delivery_date
    from typed
    where purchased_at < date '{{ var("as_of_date") }}' + 1

)

select
    order_id,
    customer_id,
    -- The source holds only the final status. On an earlier day that is news from the
    -- future, so the status is worked out from the dates known by then.
    case
        when date '{{ var("as_of_date") }}' >= date '{{ var("data_end_date") }}'
            then source_status
        when delivered_at is not null then 'delivered'
        when handed_to_carrier_at is not null then 'shipped'
        when approved_at is not null then 'approved'
        else 'created'
    end as order_status,
    purchased_at,
    approved_at,
    handed_to_carrier_at,
    delivered_at,
    estimated_delivery_date
from as_known
