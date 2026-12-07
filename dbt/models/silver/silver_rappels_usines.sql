-- Usines citées par l'estampille de chaque version de fiche (chemin « estampille »).
-- ecrite_sans_fr : code lu sans préfixe FR (« 28-177-002 »), seul dans le champ.

with lues as (
    select
        numero_fiche,
        numero_version,
        unnest(cles_usine(marque_salubrite, true)) as usine,
        cles_usine(marque_salubrite, false) as usines_avec_fr
    from {{ ref('silver_rappels') }}
)

select
    numero_fiche,
    numero_version,
    usine,
    not list_contains(usines_avec_fr, usine) as ecrite_sans_fr
from lues
