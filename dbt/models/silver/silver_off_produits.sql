-- Produits Open Food Facts portant au moins une estampille française, par instantané hebdomadaire.
-- Pour un rappel à la date T, n'utiliser que l'instantané le plus récent antérieur à T (CLAUDE.md §6).

with brut as (
    select
        cast(
            regexp_extract(filename, 'off_(\d{4}-\d{2}-\d{2})\.parquet', 1) as date
        ) as date_instantane,
        coalesce(code, '') as code,
        product_name,
        brands,
        -- emb_codes_tags seul porte l'estampille de nombreux produits : lire les deux champs
        coalesce(emb_codes, '') || ' ' || coalesce(emb_codes_tags, '') as emb,
        created_t,
        last_modified_t
    from read_parquet('{{ var("bronze_off") }}', filename = true)
    where coalesce(emb_codes, emb_codes_tags) is not null
),

lus as (
    select
        *,
        cles_usine(emb, false) as usines,
        row_number() over (
            partition by date_instantane, code order by last_modified_t desc nulls last
        ) as rang
    from brut
)

select
    date_instantane,
    code,
    ltrim(code, '0') as gtin,
    gtin_valide(code) as gtin_valide,
    product_name,
    brands,
    coalesce(norm_marque(brands), []::varchar[]) as marques,
    usines,
    to_timestamp(created_t) at time zone 'UTC' as cree_utc,
    to_timestamp(last_modified_t) at time zone 'UTC' as modifie_utc
from lus
where rang = 1 and len(usines) > 0
