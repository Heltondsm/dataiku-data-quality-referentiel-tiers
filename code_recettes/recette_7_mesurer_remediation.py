"""Recette mesurer_remediation (à faire en dernier).

Entrées : verite_terrain, clients_qualifies, referentiel_corrige
Sortie  : mesure_remediation

Compare ce que le Flow a trouvé avec la liste des erreurs cachées : par type d'erreur,
combien de clients ont été repérés et combien ont retrouvé leur vrai SIREN.
"""
import dataiku
from outils_referentiel import siren_texte


def main():
    """Mesure le repérage et la bonne identification par type d'erreur."""
    verite = dataiku.Dataset("verite_terrain").get_dataframe(infer_with_pandas=False)
    qualifies = dataiku.Dataset("clients_qualifies").get_dataframe(infer_with_pandas=False)
    referentiel = dataiku.Dataset("referentiel_corrige").get_dataframe()   # lecture souple du type

    df = verite.merge(qualifies[["id_client", "statut_identification"]], on="id_client")
    df = df.merge(referentiel[["id_client", "siren_retenu"]], on="id_client")
    df["siren_retenu"] = df["siren_retenu"].apply(siren_texte)
    df["siren_reel"] = df["siren_reel"].apply(siren_texte)
    df["repere"] = df["statut_identification"] != "fiable"
    df["bien_identifie"] = df["siren_retenu"] == df["siren_reel"]
    df["faux_siren"] = (df["siren_retenu"] != "") & ~df["bien_identifie"]

    mesure = df.groupby("type_erreur").agg(
        nb_clients=("id_client", "count"),
        nb_reperes=("repere", "sum"),
        nb_bien_identifies=("bien_identifie", "sum"),
        nb_faux_siren=("faux_siren", "sum"),
    ).reset_index()
    mesure["taux_reperage"] = (mesure["nb_reperes"] / mesure["nb_clients"]).round(3)
    mesure["taux_bonne_identification"] = (mesure["nb_bien_identifies"] / mesure["nb_clients"]).round(3)
    print(mesure.to_string())    # pour les clients sans erreur, « repéré » = fausse alerte
    dataiku.Dataset("mesure_remediation").write_with_schema(mesure)


main()
