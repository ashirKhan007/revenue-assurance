select customer_id, customer_unique_id, zip_prefix, city, state
from {{ ref('stg_customers') }}
