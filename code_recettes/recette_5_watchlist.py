"""Recette construire_watchlist.

Entrées : referentiel_corrige, sirene_prepare, bodacc_prepare, clients_en_procedure
Sortie  : watchlist

Met sous surveillance renforcée les clients qui ne sont pas (encore) en procédure
mais montrent un signal d'alerte précoce. Une ligne = un client + un signal écrit en clair.
"""
from datetime import datetime, timedelta

import dataiku
import pandas as pd
from outils_referentiel import siren_texte

JOURS_SIGNAL_BODACC = 365
AGE_MINI_SOCIETE_JOURS = 3 * 365
MOTS_CHANGEMENT = ["transfert", "gérant", "président", "dirigeant"]

SIGNAL_CESSEE = "Entreprise cessée (SIRENE)"
SIGNAL_RADIATION = "Radiation annoncée (BODACC)"
SIGNAL_VENTE = "Vente ou cession du fonds (BODACC B)"
SIGNAL_CHANGEMENT = "Transfert de siège ou changement de dirigeant (BODACC B)"
SIGNAL_COMPTES = "Aucun dépôt des comptes annoncé depuis 24 mois (BODACC C)"
NIVEAUX = {SIGNAL_CESSEE: "1 fort", SIGNAL_RADIATION: "1 fort", SIGNAL_VENTE: "1 fort",
           SIGNAL_CHANGEMENT: "2 moyen", SIGNAL_COMPTES: "3 faible"}


def signaux(clients, signal, date_signal, detail):
    """Transforme des clients en lignes de watchlist pour un signal donné."""
    return [{"id_client": c["id_client"], "raison_sociale": c["raison_sociale"], "siren": c["siren_retenu"],
             "agence": c["agence"], "encours": c["encours"], "signal": signal,
             "date_signal": date_signal(c), "detail": detail(c)} for _, c in clients.iterrows()]


def charger():
    """Lit les 4 entrées et remet les SIREN au même format."""
    ref = dataiku.Dataset("referentiel_corrige").get_dataframe()   # lecture souple du type
    sirene = dataiku.Dataset("sirene_prepare").get_dataframe(infer_with_pandas=False)
    bodacc = dataiku.Dataset("bodacc_prepare").get_dataframe(infer_with_pandas=False)
    en_procedure = dataiku.Dataset("clients_en_procedure").get_dataframe(infer_with_pandas=False)

    ref["siren_retenu"] = ref["siren_retenu"].apply(siren_texte)
    ref["encours"] = pd.to_numeric(ref["encours"], errors="coerce").fillna(0)
    ref = ref[(ref["siren_retenu"] != "") & ~ref["id_client"].isin(en_procedure["id_client"])]
    sirene["siren"] = sirene["siren"].apply(siren_texte)
    sirene["date_creation"] = pd.to_datetime(sirene["date_creation"], errors="coerce")
    bodacc["siren"] = bodacc["siren"].apply(siren_texte)
    bodacc["date_parution"] = pd.to_datetime(bodacc["date_parution"])
    for colonne in ["modification_descriptif", "type_avis", "famille"]:
        bodacc[colonne] = bodacc[colonne].fillna("")
    return ref, sirene, bodacc


def signaux_bodacc(ref, bodacc, aujourdhui):
    """Radiation, vente du fonds, transfert de siège ou changement de dirigeant (12 derniers mois)."""
    recentes = bodacc[bodacc["date_parution"] >= aujourdhui - timedelta(days=JOURS_SIGNAL_BODACC)]
    changement = recentes["modification_descriptif"].str.lower().str.contains("|".join(MOTS_CHANGEMENT))
    annonces_par_signal = {
        SIGNAL_RADIATION: recentes[recentes["famille"] == "radiation"],
        SIGNAL_VENTE: recentes[recentes["famille"] == "vente"],
        SIGNAL_CHANGEMENT: recentes[(recentes["famille"] == "modification") & changement],
    }
    lignes = []
    for signal, annonces in annonces_par_signal.items():
        touches = ref.merge(annonces[["siren", "date_parution", "type_avis", "modification_descriptif"]],
                            left_on="siren_retenu", right_on="siren")
        lignes += signaux(touches, signal, lambda c: c["date_parution"].date().isoformat(),
                          lambda c: (c["modification_descriptif"] or c["type_avis"])[:150])
    return lignes


def signaux_sirene(ref, sirene, bodacc, aujourdhui):
    """Entreprise cessée, et société de plus de 3 ans sans dépôt des comptes annoncé."""
    cessees = ref.merge(sirene[sirene["etat_administratif"] == "C"][["siren", "date_fermeture"]],
                        left_on="siren_retenu", right_on="siren")
    lignes = signaux(cessees, SIGNAL_CESSEE, lambda c: c["date_fermeture"], lambda c: "état administratif = cessée")

    avec_depot = set(bodacc.loc[bodacc["famille"] == "dpc", "siren"])
    limite = aujourdhui - timedelta(days=AGE_MINI_SOCIETE_JOURS)
    anciennes = set(sirene.loc[sirene["date_creation"] < limite, "siren"])
    sans_depot = ref[ref["siren_retenu"].isin(anciennes - avec_depot)]
    lignes += signaux(sans_depot, SIGNAL_COMPTES, lambda c: "",
                      lambda c: "à vérifier : comptes non déposés ou déposés en retard")
    return lignes


def main():
    """Construit la watchlist, signal par signal, puis la classe."""
    ref, sirene, bodacc = charger()
    aujourdhui = datetime.now()
    watchlist = pd.DataFrame(signaux_sirene(ref, sirene, bodacc, aujourdhui) + signaux_bodacc(ref, bodacc, aujourdhui))
    watchlist["niveau"] = watchlist["signal"].map(NIVEAUX)
    watchlist["nb_signaux_client"] = watchlist.groupby("id_client")["signal"].transform("count")
    watchlist["niveau_client"] = watchlist.groupby("id_client")["niveau"].transform("min")
    watchlist = watchlist.sort_values(["niveau_client", "nb_signaux_client", "encours"],
                                      ascending=[True, False, False])
    print(watchlist["signal"].value_counts().to_string())
    print(f"{watchlist['id_client'].nunique()} clients dans la watchlist")
    dataiku.Dataset("watchlist").write_with_schema(watchlist)


main()
