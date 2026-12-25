-- Quelles créances peut-on encore déclarer ?
-- Délai : 2 mois après la parution au BODACC. Les jours sont comptés à la date du dernier passage.
with encours_client as (
    select id_client, sum(encours) as encours, sum(valeur_revente) as valeur_revente
    from contrats_prepares
    group by id_client
),
passage as (
    select max(cast(date_passage as date)) as date_passage
    from indicateurs_historique
),
creances as (
    select
        r.id_client,
        greatest(0, e.encours - e.valeur_revente) as exposition_nette,
        date_diff('day', p.date_passage,
            cast(b.date_parution as date) + interval 2 month) as jours_restants
    from referentiel_corrige as r
    join procedures_ouvertes as b on b.siren = r.siren_retenu
    join encours_client as e on e.id_client = r.id_client
    cross join passage as p
)
select
    case
        when jours_restants < 0 then '3. délai dépassé'
        when jours_restants <= 15 then '1. urgent'
        else '2. à traiter'
    end as statut,
    count(*) as nb_clients,
    sum(exposition_nette) as exposition_nette
from creances
group by statut
order by statut;
