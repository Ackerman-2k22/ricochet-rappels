select date_instantane, code, count(*) as n
from {{ ref('silver_off_produits') }}
group by all
having count(*) > 1
