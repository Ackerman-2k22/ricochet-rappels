-- Une ligne par version de fiche alimentaire, telle que collectée.
-- collecte_utc : première heure à laquelle cette version était connue (pas de fuite temporelle).

with brut as (
    select *
    from read_json(
        '{{ var("bronze_rappels") }}',
        format = 'newline_delimited',
        union_by_name = true,
        hive_partitioning = false
    )
),

versions as (
    select
        *,
        row_number() over (
            partition by numero_fiche, numero_version order by _collecte_utc
        ) as rang
    from brut
    where categorie_produit = 'alimentation'
)

select
    numero_fiche,
    numero_version,
    date_publication at time zone 'UTC' as date_publication_utc,
    -- jour calendaire en France : « même jour » et « 1 à 30 jours après » se comptent ainsi
    cast(date_publication at time zone 'Europe/Paris' as date) as jour_publication,
    _collecte_utc at time zone 'UTC' as collecte_utc,
    marque_produit,
    coalesce(norm_marque(marque_produit), []::varchar[]) as marques,
    marque_salubrite,
    array_to_string(identification_produits, ',') as identification_produits,
    motif_rappel,
    sous_categorie_produit,
    libelle,
    row_number() over (
        partition by numero_fiche order by numero_version desc
    ) = 1 as derniere_version
from versions
where rang = 1
