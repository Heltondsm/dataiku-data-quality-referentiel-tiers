-- Quels clients corriger en premier ?
-- Le cumul montre la part du problème réglée en traitant la liste dans l'ordre.
with a_corriger as (
    select
        r.id_client,
        r.agence,
        r.siren_propose,
        sum(c.encours) as encours
    from referentiel_corrige as r
    join contrats_prepares as c on c.id_client = r.id_client
    where r.siren_verifie is null
    group by r.id_client, r.agence, r.siren_propose
)
select
    id_client,
    agence,
    encours,
    case when siren_propose is null then 'à traiter à la main' else 'SIREN à valider' end as action,
    round(100.0 * sum(encours) over (order by encours desc, id_client)
        / sum(encours) over (), 1) as part_cumulee
from a_corriger
order by encours desc, id_client
limit 10;
