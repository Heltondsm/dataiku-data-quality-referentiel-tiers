"""Outils communs aux recettes du projet (bibliothèque du projet Dataiku).

Dans Dataiku : menu Code (</>) > Libraries > dossier python > nouveau fichier outils_referentiel.py.
Les recettes l'importent avec : from outils_referentiel import ...
"""
import math
import time

import requests

LONGUEUR_SIREN = 9
CHIFFRE_MAX = 9
NB_ESSAIS = 5
CODES_A_REESSAYER = {429, 500, 502, 503, 504}
URL_RECHERCHE_ENTREPRISES = "https://recherche-entreprises.api.gouv.fr/search"


def cle_siren_valide(siren):
    """Clé de contrôle du SIREN (algorithme de Luhn) : un chiffre sur deux est doublé,
    on retire 9 au-delà de 9, et la somme doit être un multiple de 10."""
    if len(siren) != LONGUEUR_SIREN or not siren.isdigit():
        return False
    total = 0
    for position, chiffre in enumerate(siren):
        valeur = int(chiffre) * (2 if position % 2 == 1 else 1)
        total += valeur - CHIFFRE_MAX if valeur > CHIFFRE_MAX else valeur
    return total % 10 == 0


def siren_texte(valeur):
    """Remet un SIREN en texte de 9 chiffres, même si Dataiku l'a lu comme un nombre
    (805310992.0, ou 36881285 sans son zéro de tête). Vide si ce n'est pas un SIREN."""
    vide = valeur is None or (isinstance(valeur, float) and math.isnan(valeur))
    texte = "" if vide else str(valeur)
    texte = texte.strip().removesuffix(".0")
    return texte.zfill(LONGUEUR_SIREN) if texte.isdigit() else ""


def appeler_api(url, params, timeout=30, refus_vide=False):
    """Appelle une API en JSON et réessaie si elle est saturée ou injoignable.
    Avec refus_vide=True, une requête refusée (code 400) renvoie None au lieu d'une erreur."""
    for essai in range(NB_ESSAIS):
        try:
            reponse = requests.get(url, params=params, timeout=timeout,
                                   headers={"User-Agent": "projet-dataiku-portfolio/1.0"})
        except requests.RequestException:
            time.sleep(2 * (essai + 1))
            continue
        if reponse.status_code in CODES_A_REESSAYER:
            time.sleep(2 * (essai + 1))
            continue
        if refus_vide and reponse.status_code == requests.codes.bad_request:
            return None
        reponse.raise_for_status()
        return reponse.json()
    raise RuntimeError(f"API indisponible : {url}")
