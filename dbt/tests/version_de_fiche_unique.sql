-- Une version de fiche n'apparaît qu'une fois, même si elle a été collectée plusieurs fois.
select numero_fiche, numero_version, count(*) as n
from {{ ref('silver_rappels') }}
group by all
having count(*) > 1
