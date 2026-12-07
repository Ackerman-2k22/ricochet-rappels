-- Toute clé d'usine respecte FR-DD-CCC-EEE (FR-97D-CC-EEE dans les DOM).
select 'rappels' as cote, usine from {{ ref('silver_rappels_usines') }}
where not regexp_full_match(usine, 'FR-(97\d-\d{2}|(\d{2}|2A|2B)-\d{3})-\d{3}')
union all
select 'off', usine from {{ ref('silver_off_usines') }}
where not regexp_full_match(usine, 'FR-(97\d-\d{2}|(\d{2}|2A|2B)-\d{3})-\d{3}')
