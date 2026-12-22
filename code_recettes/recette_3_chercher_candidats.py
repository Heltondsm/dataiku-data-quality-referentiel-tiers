"""Recette chercher_candidats : clients_a_corriger -> candidats_sirene.

Pour chaque client mal identifié, on cherche dans SIRENE les entreprises qui
pourraient être la bonne, à partir de sa raison sociale et de son code postal.
Recherche en cascade : nom + code postal, puis nom seul, puis mot le plus long + code postal.
"""
import time

import dataiku
import pandas as pd
from outils_referentiel import URL_RECHERCHE_ENTREPRISES, appeler_api

PAUSE_SECONDES = 0.15
NB_CANDIDATS = 5
LONGUEUR_CODE_POSTAL = 5
LONGUEUR_NOM_MINI = 3
LONGUEUR_MOT_MINI = 4
COLONNES = ["id_client", "siren_propose", "nom_propose", "etat_propose", "niveau_recherche"]


def recherches(nom, code_postal):
    """Les recherches à tenter, de la plus précise à la plus large."""
    etapes = []
    if len(code_postal) == LONGUEUR_CODE_POSTAL:
        etapes.append({"q": nom, "code_postal": code_postal})
    etapes.append({"q": nom})
    mot = max(nom.split(), key=len)
    if len(mot) >= LONGUEUR_MOT_MINI and len(code_postal) == LONGUEUR_CODE_POSTAL:
        etapes.append({"q": mot, "code_postal": code_postal})
    return etapes


def candidats_du_client(client):
    """Les candidats de la première recherche qui trouve quelque chose."""
    nom = str(client["nom_normalise"] or "")
    code_postal = str(client["code_postal"] or "")
    if len(nom) < LONGUEUR_NOM_MINI:
        return []
    for niveau, params in enumerate(recherches(nom, code_postal), start=1):
        reponse = appeler_api(URL_RECHERCHE_ENTREPRISES, {**params, "per_page": NB_CANDIDATS}, refus_vide=True)
        resultats = reponse["results"] if reponse else []   # recherche refusée : aucun candidat
        time.sleep(PAUSE_SECONDES)
        if resultats:
            return [{"id_client": client["id_client"], "siren_propose": e["siren"],
                     "nom_propose": e.get("nom_raison_sociale") or e.get("nom_complet") or "",
                     "etat_propose": e.get("etat_administratif") or "",
                     "niveau_recherche": niveau} for e in resultats]
    return []


def main():
    """Cherche des candidats pour chaque client à corriger."""
    clients = dataiku.Dataset("clients_a_corriger").get_dataframe(infer_with_pandas=False)
    lignes = []
    for _, client in clients.iterrows():
        lignes.extend(candidats_du_client(client))
    sortie = pd.DataFrame(lignes, columns=COLONNES)
    print(f"{sortie['id_client'].nunique()} clients avec au moins un candidat, sur {len(clients)}")
    dataiku.Dataset("candidats_sirene").write_with_schema(sortie)


main()
