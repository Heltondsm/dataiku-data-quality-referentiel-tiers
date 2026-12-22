"""Recette garder_meilleur_candidat : correspondances -> propositions_correction.

Lit la distance calculée par le Fuzzy join (colonne meta), garde le candidat
le plus proche pour chaque client, puis classe la liste par encours.
"""
import json

import dataiku
import pandas as pd

TYPE_DISTANCE_NOM = "LEVENSHTEIN"


def distance_du_nom(meta):
    """La colonne meta contient un bloc par condition du Fuzzy join :
    on prend la distance du bloc qui compare les noms."""
    try:
        blocs = json.loads(meta)
    except (TypeError, ValueError):
        return None
    for bloc in blocs:
        if bloc.get("distanceType") == TYPE_DISTANCE_NOM:
            return bloc.get("distance")
    return None


def main():
    """Garde le meilleur candidat de chaque client."""
    df = dataiku.Dataset("correspondances").get_dataframe(infer_with_pandas=False)
    df["distance_nom"] = df["meta"].apply(distance_du_nom)
    df["encours"] = pd.to_numeric(df["encours"], errors="coerce")
    df["niveau_recherche"] = pd.to_numeric(df["niveau_recherche"], errors="coerce")

    # à distance égale : entreprise active d'abord (A avant C), puis la recherche la plus précise
    df = df.sort_values(["id_client", "distance_nom", "etat_propose", "niveau_recherche"])
    meilleurs = df.drop_duplicates("id_client").drop(columns=["meta"])
    meilleurs = meilleurs.sort_values("encours", ascending=False)

    print(f"{len(meilleurs)} propositions de correction, pour {len(df)} correspondances")
    dataiku.Dataset("propositions_correction").write_with_schema(meilleurs)


main()
