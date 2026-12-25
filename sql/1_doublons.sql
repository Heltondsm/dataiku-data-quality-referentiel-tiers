-- Quels clients sont enregistrés deux fois ?
-- Même SIREN vérifié : on garde le client le plus ancien, les autres sont à fusionner.
with clients_classes as (
    select
        id_client,
        siren_verifie,
        date_entree_relation,
        first_value(id_client) over (
            partition by siren_verifie order by date_entree_relation, id_client
        ) as client_a_garder,
        row_number() over (
            partition by siren_verifie order by date_entree_relation, id_client
        ) as rang
    from referentiel_corrige
    where siren_verifie is not null
)
select
    id_client as client_a_fusionner,
    client_a_garder,
    date_entree_relation
from clients_classes
where rang > 1
order by client_a_garder;
