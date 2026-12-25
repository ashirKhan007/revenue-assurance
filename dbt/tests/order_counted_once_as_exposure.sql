-- Exposure is added up across cases, so an order may be in it only once.
select entity_id
from {{ ref('detected_exceptions') }}
where class = 'potential_exposure'
group by entity_id
having count(*) > 1
