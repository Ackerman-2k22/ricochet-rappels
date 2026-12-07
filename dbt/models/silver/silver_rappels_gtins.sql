-- Codes-barres valides de chaque version de fiche (premier champ de identification_produits,
-- clé GS1 vérifiée, codes internes aux magasins écartés), sans zéros de tête.

select
    numero_fiche,
    numero_version,
    unnest(gtins_rappel(identification_produits)) as gtin
from {{ ref('silver_rappels') }}
