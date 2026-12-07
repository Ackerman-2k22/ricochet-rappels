-- Exemple de référence (CLAUDE.md §1) : le 1er octobre 2026, cinq marques rappelées sous FR 71.158.001.
select count(distinct r.marque_produit) as marques
from {{ ref('silver_rappels') }} r
join {{ ref('silver_rappels_usines') }} u using (numero_fiche, numero_version)
where u.usine = 'FR-71-158-001' and r.jour_publication = date '2026-10-01'
having count(distinct r.marque_produit) <> 5
