select order_id
from {{ ref('fct_orders') }}
where greatest(purchased_at, approved_at, handed_to_carrier_at, delivered_at)
    >= date '{{ var("as_of_date") }}' + 1
