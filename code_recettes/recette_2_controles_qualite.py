"""Recette controles_qualite.

Entrées : clients_prepares, sirene_prepare, encours_par_client, dictionnaire_regles
Sorties : clients_qualifies, anomalies, qualite_par_regle

Applique les règles du dictionnaire à chaque client, mesure la qualité en nombre
de clients et en part de l'encours, puis arrête le Flow si une règle bloquante échoue.
"""
from datetime import datetime
from difflib import SequenceMatcher

import dataiku
import pandas as pd
from outils_referentiel import LONGUEUR_SIREN, cle_siren_valide

LONGUEUR_SIRET = 14
SEUIL_NOM_PAR_DEFAUT = 0.6

# noms de colonnes produits par la recette Group
RENOMMAGE_GROUP = {"encours_sum": "encours", "valeur_revente_sum": "valeur_revente",
                   "count": "nb_contrats", "contrat_incomplet_sum": "nb_contrats_incomplets"}

COLONNES_SORTIE = ["id_client", "raison_sociale", "nom_normalise", "siren_saisi", "siren_candidat",
                   "siren_verifie", "code_postal", "agence", "date_entree_relation", "nom_sirene",
                   "etat_administratif", "similarite_nom", "statut_identification", "surveillable",
                   "client_a_garder", "encours", "valeur_revente", "nb_contrats"]


class ControleBloquantError(Exception):
    """Levée quand une règle bloquante du dictionnaire n'est pas respectée."""


def similarite(nom_a, nom_b):
    """Ressemblance de deux noms entre 0 et 1 : le meilleur score entre la comparaison
    lettre à lettre et la part des mots du nom court présents dans le nom long."""
    if not nom_a or not nom_b:
        return 0.0
    lettres = SequenceMatcher(None, nom_a, nom_b).ratio()
    mots_a, mots_b = set(nom_a.split()), set(nom_b.split())
    court, long_ = sorted([mots_a, mots_b], key=len)
    mots = len(court & long_) / len(court) if court else 0.0
    return round(max(lettres, mots), 3)


def charger():
    """Lit les 4 entrées et les remet au bon format."""
    clients = dataiku.Dataset("clients_prepares").get_dataframe(infer_with_pandas=False)
    sirene = dataiku.Dataset("sirene_prepare").get_dataframe(infer_with_pandas=False)
    encours = dataiku.Dataset("encours_par_client").get_dataframe().rename(columns=RENOMMAGE_GROUP)
    regles = dataiku.Dataset("dictionnaire_regles").get_dataframe(infer_with_pandas=False)

    for colonne in ["siren_saisi", "siren_nettoye", "siren_candidat", "nom_normalise"]:
        clients[colonne] = clients[colonne].fillna("").astype(str)
    for colonne in ["nom_sirene_normalise", "sigle"]:
        sirene[colonne] = sirene[colonne].fillna("").astype(str)
    for colonne in ["encours", "valeur_revente", "nb_contrats", "nb_contrats_incomplets"]:
        encours[colonne] = pd.to_numeric(encours[colonne], errors="coerce")
    regles = regles.set_index("code_regle")
    regles["seuil"] = regles["seuil"].fillna("").astype(str)
    return clients, sirene, encours, regles


def appliquer_regles(clients, sirene, encours, seuil_nom):
    """Rapproche chaque client de SIRENE et calcule une colonne vrai/faux par règle."""
    df = clients.merge(sirene, how="left", left_on="siren_candidat", right_on="siren")
    df = df.merge(encours, how="left", on="id_client")
    for colonne in ["encours", "valeur_revente"]:
        df[colonne] = df[colonne].fillna(0).round().astype("int64")
    df["nb_contrats_incomplets"] = df["nb_contrats_incomplets"].fillna(0)
    df["trouve_sirene"] = df["siren"].notna()
    df["similarite_nom"] = [
        max(similarite(nom, nom_sirene), similarite(nom, sigle.lower()))
        for nom, nom_sirene, sigle in zip(df["nom_normalise"], df["nom_sirene_normalise"].fillna(""),
                                          df["sigle"].fillna(""), strict=True)
    ]

    longueur = df["siren_nettoye"].str.len()
    df["R01"] = df["siren_nettoye"] == ""
    df["R02"] = ~df["R01"] & ~longueur.isin([LONGUEUR_SIREN, LONGUEUR_SIRET])
    df["R03"] = longueur == LONGUEUR_SIRET
    df["R11"] = (df["siren_saisi"] != df["siren_nettoye"]) & ~df["R01"]
    df["cle_ok"] = df["siren_candidat"].apply(cle_siren_valide)
    df["R04"] = (df["siren_candidat"].str.len() == LONGUEUR_SIREN) & ~df["cle_ok"]
    df["R05"] = df["cle_ok"] & ~df["trouve_sirene"]
    df["R06"] = df["trouve_sirene"] & (df["etat_administratif"] == "C")
    df["R07"] = df["trouve_sirene"] & (df["similarite_nom"] < seuil_nom)
    df["R09"] = df["nb_contrats_incomplets"] > 0

    # doublon : même SIREN, même entreprise, plusieurs numéros clients -> on garde le plus ancien
    coherents = df[df["trouve_sirene"] & ~df["R07"]].sort_values("date_entree_relation")
    rang = coherents.groupby("siren_candidat").cumcount()
    df["R08"] = False
    df.loc[rang[rang > 0].index, "R08"] = True
    premier = coherents.drop_duplicates("siren_candidat").set_index("siren_candidat")["id_client"]
    df["client_a_garder"] = df["siren_candidat"].map(premier).where(df["R08"], "")

    df["siren_verifie"] = df["siren_candidat"].where(df["cle_ok"] & df["trouve_sirene"] & ~df["R07"], "")
    df["surveillable"] = df["siren_verifie"] != ""
    df["statut_identification"] = df.apply(statut, axis=1)
    return df


def statut(ligne):
    """Statut d'identification d'un client."""
    if not ligne["surveillable"]:
        return "à corriger"
    if ligne["R08"]:
        return "doublon à fusionner"
    if ligne["R03"] or ligne["R11"]:
        return "corrigé automatiquement"
    return "fiable"


DETAILS = {
    "R01": lambda r: "aucun SIREN saisi",
    "R02": lambda r: f"saisi : « {r['siren_saisi']} »",
    "R03": lambda r: f"{r['siren_nettoye']} -> {r['siren_candidat']}",
    "R04": lambda r: f"{r['siren_candidat']} : clé fausse",
    "R05": lambda r: f"{r['siren_candidat']} absent de SIRENE",
    "R06": lambda r: f"cessée le {r['date_fermeture'] or '?'}",
    "R07": lambda r: f"saisi « {r['raison_sociale']} », SIRENE « {r['nom_sirene']} » ({r['similarite_nom']})",
    "R08": lambda r: f"même entreprise que {r['client_a_garder']}",
    "R09": lambda r: f"{int(r['nb_contrats_incomplets'])} contrat(s) incomplet(s)",
    "R11": lambda r: f"« {r['siren_saisi']} » -> {r['siren_nettoye']}",
}


def lister_anomalies(df, regles):
    """Une ligne par client et par règle non respectée, triée par encours."""
    lignes = []
    for code, detail in DETAILS.items():
        for _, client in df[df[code]].iterrows():
            lignes.append({"id_client": client["id_client"], "raison_sociale": client["raison_sociale"],
                           "code_regle": code, "dimension": regles.loc[code, "dimension"],
                           "libelle": regles.loc[code, "libelle"], "detail": detail(client),
                           "encours": round(client["encours"], 2)})
    return pd.DataFrame(lignes).sort_values("encours", ascending=False)


def mesurer_qualite(df, regles, sirene):
    """Une ligne par règle : clients touchés, part de l'encours, valeur mesurée."""
    total_clients, total_encours = len(df), df["encours"].sum()
    synthese = []
    for code in regles.index:
        if code in DETAILS:
            touches = df[df[code]]
            synthese.append({"code_regle": code, "nb_clients": len(touches),
                             "part_clients": round(len(touches) / total_clients, 4),
                             "encours_concerne": round(touches["encours"].sum(), 2),
                             "part_encours": round(touches["encours"].sum() / total_encours, 4)})

    derniere_collecte = pd.to_datetime(sirene["date_collecte"], utc=True).max().tz_convert(None)
    age_jours = (datetime.now() - derniere_collecte).days
    synthese.append({"code_regle": "R10", "valeur_mesuree": age_jours})

    encours_surveillable = df.loc[df["surveillable"], "encours"].sum()
    part_surveillable = round(encours_surveillable / total_encours, 4)
    synthese.append({"code_regle": "R12", "nb_clients": int(df["surveillable"].sum()),
                     "part_clients": round(df["surveillable"].mean(), 4),
                     "encours_concerne": round(encours_surveillable, 2),
                     "part_encours": part_surveillable, "valeur_mesuree": part_surveillable})

    qualite = pd.DataFrame(synthese)
    est_r09 = qualite["code_regle"] == "R09"
    qualite.loc[est_r09, "valeur_mesuree"] = qualite.loc[est_r09, "part_clients"]
    qualite = qualite.merge(regles[["dimension", "libelle", "seuil", "bloquante"]],
                            left_on="code_regle", right_index=True)
    qualite["statut"] = qualite.apply(verdict, axis=1)
    qualite["date_controle"] = datetime.now()
    return qualite


def verdict(ligne):
    """OK / KO pour une règle bloquante, info sinon."""
    if ligne["bloquante"] != "oui" or ligne["seuil"] == "":
        return "info"
    seuil, mesure = float(ligne["seuil"]), ligne["valeur_mesuree"]
    if ligne["code_regle"] == "R12":            # R12 : il faut AU MOINS le seuil
        return "OK" if mesure >= seuil else "KO"
    return "OK" if mesure <= seuil else "KO"    # R09, R10 : il faut AU PLUS le seuil


def main():
    """Contrôle le référentiel, écrit les 3 sorties, puis bloque si besoin."""
    seuil_nom = float(dataiku.get_custom_variables().get("seuil_similarite_nom", SEUIL_NOM_PAR_DEFAUT))
    clients, sirene, encours, regles = charger()
    df = appliquer_regles(clients, sirene, encours, seuil_nom)
    qualite = mesurer_qualite(df, regles, sirene)

    # on écrit d'abord, pour garder la trace de ce qui a fait échouer
    dataiku.Dataset("clients_qualifies").write_with_schema(df[COLONNES_SORTIE])
    dataiku.Dataset("anomalies").write_with_schema(lister_anomalies(df, regles))
    dataiku.Dataset("qualite_par_regle").write_with_schema(qualite)
    print(qualite[["code_regle", "libelle", "valeur_mesuree", "seuil", "statut"]].to_string())

    echecs = qualite[qualite["statut"] == "KO"]
    if len(echecs) > 0:
        raise ControleBloquantError("CONTRÔLE BLOQUANT : " + " ; ".join(
            f"{r.code_regle} {r.libelle} = {r.valeur_mesuree} (seuil {r.seuil})" for r in echecs.itertuples()))


main()
