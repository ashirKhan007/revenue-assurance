{# Every row belongs to an order in the source, whatever as_of_date is. The marts drop
   rows of unknown orders, so an orphan has to be caught here or it would vanish. #}
{% test no_orphan_orders(model) %}
select model.order_id
from {{ model }} as model
where not exists (
    select 1
    from {{ source('raw', 'orders') }} as orders
    where orders.order_id = model.order_id and {{ current_batch('orders') }}
)
{% endtest %}
