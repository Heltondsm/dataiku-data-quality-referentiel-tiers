-- Quelles agences portent le plus de risque ?
with encours_client as (
    select id_client, sum(encours) as encours, sum(valeur_revente) as valeur_revente
    from contrats_prepares
    group by id_client
),
par_agence as (
    select
        r.agence,
        count(*) as clients_en_procedure,
        sum(greatest(0, e.encours - e.valeur_revente)) as exposition_nette
    from referentiel_corrige as r
    join procedures_ouvertes as b on b.siren = r.siren_retenu
    join encours_client as e on e.id_client = r.id_client
    group by r.agence
)
select
    rank() over (order by exposition_nette desc) as rang,
    agence,
    clients_en_procedure,
    exposition_nette,
    round(100.0 * exposition_nette / sum(exposition_nette) over (), 1) as part_exposition
from par_agence
order by rang;
