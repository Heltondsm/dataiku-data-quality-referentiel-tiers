"""Recette de secours choisir_candidat : clients_a_corriger + candidats_prepares -> propositions_correction.

Remplace le Fuzzy join et la recette 3c si besoin : compare le nom de chaque client
à celui de ses candidats (distance de Damerau-Levenshtein divisée par la longueur
du nom du client) et garde le plus proche.
"""
import dataiku
import pandas as pd

SEUIL_DISTANCE = 0.30      # au-delà de 30 %, les noms sont trop différents


def distance(nom_a, nom_b):
    """Nombre de lettres à ajouter, enlever, changer ou échanger pour passer de nom_a à nom_b."""
    table = [[0] * (len(nom_b) + 1) for _ in range(len(nom_a) + 1)]
    for i in range(len(nom_a) + 1):
        table[i][0] = i
    for j in range(len(nom_b) + 1):
        table[0][j] = j
    for i in range(1, len(nom_a) + 1):
        for j in range(1, len(nom_b) + 1):
            cout = 0 if nom_a[i - 1] == nom_b[j - 1] else 1
            table[i][j] = min(table[i - 1][j] + 1, table[i][j - 1] + 1, table[i - 1][j - 1] + cout)
            if i > 1 and j > 1 and nom_a[i - 1] == nom_b[j - 2] and nom_a[i - 2] == nom_b[j - 1]:
                table[i][j] = min(table[i][j], table[i - 2][j - 2] + 1)
    return table[len(nom_a)][len(nom_b)]


def main():
    """Garde, pour chaque client, le candidat au nom le plus proche."""
    clients = dataiku.Dataset("clients_a_corriger").get_dataframe(infer_with_pandas=False)
    candidats = dataiku.Dataset("candidats_prepares").get_dataframe(infer_with_pandas=False)

    paires = clients.merge(candidats, on="id_client")
    noms_clients = paires["nom_normalise"].fillna("")
    noms_candidats = paires["nom_propose_normalise"].fillna("")
    paires["distance_nom"] = [distance(a, b) / max(len(a), 1)
                              for a, b in zip(noms_clients, noms_candidats, strict=True)]
    paires = paires[paires["distance_nom"] <= SEUIL_DISTANCE]

    meilleurs = paires.sort_values("distance_nom").drop_duplicates("id_client")
    meilleurs["encours"] = pd.to_numeric(meilleurs["encours"], errors="coerce")
    meilleurs = meilleurs.sort_values("encours", ascending=False)
    print(f"{len(meilleurs)} propositions sur {clients['id_client'].nunique()} clients à corriger")
    dataiku.Dataset("propositions_correction").write_with_schema(meilleurs)


main()
