"""Recette calculer_indicateurs.

Entrées : clients_qualifies, referentiel_corrige, clients_en_procedure, watchlist
Sortie  : indicateurs_historique (cocher « Append instead of overwrite »)

Une ligne d'indicateurs par passage du Flow : en mode ajout, les passages
s'empilent et forment l'historique.
"""
from datetime import datetime

import dataiku
import pandas as pd

ORIGINE_REMEDIATION = "proposé par la remédiation"


def en_nombre(df, colonnes):
    """Convertit des colonnes en nombres (vide -> 0)."""
    for colonne in colonnes:
        df[colonne] = pd.to_numeric(df[colonne], errors="coerce").fillna(0)


def main():
    """Calcule les indicateurs du passage et les ajoute à l'historique."""
    qualifies = dataiku.Dataset("clients_qualifies").get_dataframe(infer_with_pandas=False)
    referentiel = dataiku.Dataset("referentiel_corrige").get_dataframe()   # lecture souple du type
    procedures = dataiku.Dataset("clients_en_procedure").get_dataframe(infer_with_pandas=False)
    watchlist = dataiku.Dataset("watchlist").get_dataframe(infer_with_pandas=False)

    en_nombre(qualifies, ["encours"])
    en_nombre(referentiel, ["encours"])
    en_nombre(procedures, ["encours", "exposition_nette", "jours_restants"])
    en_nombre(watchlist, ["encours"])
    qualifies["surveillable"] = qualifies["surveillable"].astype(str).str.lower() == "true"
    referentiel["surveillable_apres"] = referentiel["siren_retenu"].fillna("").astype(str).str.strip() != ""

    encours_total = qualifies["encours"].sum()
    encours_avant = qualifies.loc[qualifies["surveillable"], "encours"].sum()
    encours_apres = referentiel.loc[referentiel["surveillable_apres"], "encours"].sum()
    ligne = {
        "date_passage": datetime.now(),
        "nb_clients": len(qualifies),
        "encours_total": round(encours_total, 2),
        "part_clients_surveillables_avant": round(qualifies["surveillable"].mean(), 4),
        "part_encours_surveillable_avant": round(encours_avant / encours_total, 4),
        "part_encours_surveillable_apres": round(encours_apres / encours_total, 4),
        "nb_clients_a_corriger": int((qualifies["statut_identification"] == "à corriger").sum()),
        "nb_corrections_proposees": int((referentiel["origine_siren"] == ORIGINE_REMEDIATION).sum()),
        "nb_doublons": int((qualifies["statut_identification"] == "doublon à fusionner").sum()),
        "nb_clients_en_procedure": len(procedures),
        "nb_en_procedure_delai_ouvert": int((procedures["jours_restants"] >= 0).sum()),
        "nb_en_procedure_grace_remediation": int((procedures["origine_siren"] == ORIGINE_REMEDIATION).sum()),
        "encours_en_procedure": round(procedures["encours"].sum(), 2),
        "exposition_nette_en_procedure": round(procedures["exposition_nette"].sum(), 2),
        "nb_clients_watchlist": watchlist["id_client"].nunique(),
        "encours_watchlist": round(watchlist.drop_duplicates("id_client")["encours"].sum(), 2),
    }
    print(pd.Series(ligne).to_string())
    dataiku.Dataset("indicateurs_historique").write_with_schema(pd.DataFrame([ligne]))


main()
