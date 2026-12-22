"""Recette collecter_bodacc : referentiel_corrige -> bodacc_annonces.

Lit au BODACC les annonces des 24 derniers mois qui concernent nos clients :
procédures collectives (A), modifications et ventes (B), dépôts des comptes (C), radiations.
"""
import time
from datetime import date, datetime, timedelta

import dataiku
import pandas as pd
from outils_referentiel import LONGUEUR_SIREN, appeler_api, siren_texte

URL_API = ("https://bodacc-datadila.opendatasoft.com/api/explore/v2.1/catalog/"
           "datasets/annonces-commerciales/exports/json")
FAMILLES = ["collective", "modification", "vente", "dpc", "radiation"]
JOURS_HISTORIQUE = 730
TAILLE_LOT = 40            # nombre de SIREN demandés en une seule requête
PAUSE_SECONDES = 0.3


def annonces_du_lot(lot, depuis):
    """Toutes les annonces BODACC d'un lot de SIREN."""
    familles = ", ".join(f'"{famille}"' for famille in FAMILLES)
    registres = " or ".join(f'registre="{siren}"' for siren in lot)
    filtre = f'dateparution >= "{depuis}" and familleavis in ({familles}) and ({registres})'
    return appeler_api(URL_API, {"where": filtre}, timeout=120)


def ligne_annonce(annonce, lot):
    """Une annonce -> une ligne ; le jugement et la modification restent en JSON (dépliés dans Prepare)."""
    registres = [r for r in (annonce.get("registre") or []) if r.isdigit() and len(r) == LONGUEUR_SIREN]
    siren = next((r for r in registres if r in lot), registres[0] if registres else "")
    return {"id_annonce": annonce["id"], "siren": siren, "date_parution": annonce.get("dateparution"),
            "famille": annonce.get("familleavis"), "famille_libelle": annonce.get("familleavis_lib"),
            "type_avis": annonce.get("typeavis_lib"), "nom_annonce": annonce.get("commercant"),
            "tribunal": annonce.get("tribunal"), "jugement": annonce.get("jugement") or "",
            "modification": annonce.get("modificationsgenerales") or "", "depot": annonce.get("depot") or ""}


def main():
    """Collecte les annonces de tous les SIREN retenus, par lots."""
    referentiel = dataiku.Dataset("referentiel_corrige").get_dataframe()   # lecture souple du type
    sirens = sorted({siren_texte(s) for s in referentiel["siren_retenu"]} - {""})
    depuis = date.today() - timedelta(days=JOURS_HISTORIQUE)
    print(f"{len(sirens)} SIREN, annonces depuis le {depuis}")

    lignes, deja_vues = [], set()
    for debut in range(0, len(sirens), TAILLE_LOT):
        lot = sirens[debut:debut + TAILLE_LOT]
        for annonce in annonces_du_lot(lot, depuis):
            ligne = ligne_annonce(annonce, lot)
            if ligne["siren"] and ligne["id_annonce"] not in deja_vues:
                deja_vues.add(ligne["id_annonce"])
                lignes.append(ligne)
        time.sleep(PAUSE_SECONDES)
        print(f"  {min(debut + TAILLE_LOT, len(sirens))} / {len(sirens)} SIREN, {len(lignes)} annonces")

    sortie = pd.DataFrame(lignes)
    sortie["date_collecte"] = datetime.now()
    dataiku.Dataset("bodacc_annonces").write_with_schema(sortie)


main()
