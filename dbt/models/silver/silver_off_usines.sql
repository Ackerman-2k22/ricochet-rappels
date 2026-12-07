-- Une ligne par (instantané, produit, usine) : le côté Open Food Facts du graphe usines ↔ produits.

select
    date_instantane,
    code,
    gtin,
    gtin_valide,
    unnest(usines) as usine
from {{ ref('silver_off_produits') }}
