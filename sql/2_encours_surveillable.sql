-- Quelle part de l'encours peut être surveillée, avant et après la remédiation ?
-- L'encours est recalculé depuis les contrats.
with encours_client as (
    select id_client, sum(encours) as encours
    from contrats_prepares
    group by id_client
)
select
    count(*) as nb_clients,
    sum(e.encours) as encours_total,
    round(100.0 * sum(case when r.siren_verifie is not null then e.encours else 0 end)
        / sum(e.encours), 1) as part_avant,
    round(100.0 * sum(case when r.siren_retenu is not null then e.encours else 0 end)
        / sum(e.encours), 1) as part_apres
from referentiel_corrige as r
left join encours_client as e on e.id_client = r.id_client;
