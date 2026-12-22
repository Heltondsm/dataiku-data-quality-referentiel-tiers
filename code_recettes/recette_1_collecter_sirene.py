"""Recette collecter_sirene : clients_prepares -> sirene_entreprises.

Pour chaque SIREN candidat, on lit la fiche de l'entreprise (données SIRENE)
sur l'API publique Recherche d'entreprises.
"""
import time
from datetime import datetime

import dataiku
import pandas as pd
from outils_referentiel import LONGUEUR_SIREN, URL_RECHERCHE_ENTREPRISES, appeler_api

PAUSE_SECONDES = 0.15      # l'API accepte 7 appels par seconde


def fiche_sirene(siren, entreprise, date_collecte):
    """Garde les champs utiles d'une entreprise renvoyée par l'API."""
    siege = entreprise.get("siege") or {}
    return {
        "siren": siren,
        "nom_sirene": entreprise.get("nom_raison_sociale") or entreprise.get("nom_complet") or "",
        "sigle": entreprise.get("sigle") or "",
        "etat_administratif": entreprise.get("etat_administratif") or "",
        "date_fermeture": entreprise.get("date_fermeture") or "",
        "date_creation": entreprise.get("date_creation") or "",
        "naf": entreprise.get("activite_principale") or "",
        "nature_juridique": entreprise.get("nature_juridique") or "",
        "code_postal_siege": siege.get("code_postal") or "",
        "date_collecte": date_collecte,
    }


def main():
    """Collecte les fiches SIRENE de tous les SIREN candidats."""
    clients = dataiku.Dataset("clients_prepares").get_dataframe(infer_with_pandas=False)
    candidats = clients["siren_candidat"].fillna("").astype(str)
    sirens = sorted({s for s in candidats if len(s) == LONGUEUR_SIREN and s.isdigit()})
    print(f"{len(sirens)} SIREN à vérifier")

    date_collecte = datetime.now()
    fiches = []
    for numero, siren in enumerate(sirens, start=1):
        for entreprise in appeler_api(URL_RECHERCHE_ENTREPRISES, {"q": siren, "per_page": 1})["results"]:
            if entreprise["siren"] == siren:   # la recherche peut renvoyer une autre entreprise
                fiches.append(fiche_sirene(siren, entreprise, date_collecte))
        time.sleep(PAUSE_SECONDES)
        if numero % 200 == 0:
            print(f"  {numero} / {len(sirens)}")

    sortie = pd.DataFrame(fiches)
    print(f"{len(sortie)} entreprises trouvées")
    dataiku.Dataset("sirene_entreprises").write_with_schema(sortie)


main()
