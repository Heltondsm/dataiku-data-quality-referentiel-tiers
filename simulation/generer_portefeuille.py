"""Fabrique le portefeuille SIMULÉ d'une société de crédit-bail, rattaché à de vraies entreprises.

Réel : les entreprises (SIREN, nom, adresse, activité) lues sur l'API Recherche d'entreprises
(données SIRENE), et les procédures collectives lues au BODACC.
Inventé : les contrats (matériel, montants, dates) et les erreurs de saisie.

Le hasard est fixé (GRAINE), mais les API changent chaque jour : la liste
d'entreprises peut bouger un peu d'un jour à l'autre.

Sorties :
    donnees/clients_brut.csv   le référentiel clients, avec ses erreurs
    donnees/contrats.csv       les contrats de crédit-bail
    donnees/ref_materiel.csv   la table de référence des matériels
    donnees_mesure/verite_terrain.csv      les erreurs cachées (pour la mesure finale)

Lancer depuis le dossier Projet_Dataiku :
    /opt/anaconda3/bin/python simulation/generer_portefeuille.py
"""
import csv
import json
import random
import sys
import time
from datetime import date, timedelta
from pathlib import Path

DOSSIER = Path(__file__).resolve().parent.parent
# bibliothèque commune avec les recettes Dataiku
sys.path.insert(0, str(DOSSIER / "code_recettes" / "bibliotheque"))
# pylint: disable-next=wrong-import-position
from outils_referentiel import (  # noqa: E402
    LONGUEUR_SIREN,
    URL_RECHERCHE_ENTREPRISES,
    appeler_api,
    cle_siren_valide,
)

GRAINE = 2027
URL_ENTREPRISES = URL_RECHERCHE_ENTREPRISES
URL_BODACC = ("https://bodacc-datadila.opendatasoft.com/api/explore/v2.1/catalog/"
              "datasets/annonces-commerciales/records")
DEPARTEMENTS = ["75", "77", "78", "91", "92", "93", "94", "95"]
NATURES = "5499,5710"          # SARL et SAS (unipersonnelles comprises) : pas d'entrepreneurs individuels (RGPD)
TRANCHES = "01,02,03,11,12"    # de 1 à 49 salariés
AUJOURDHUI = date.today()

NB_PAR_REQUETE = 25
NB_EN_PROCEDURE = 90
NB_CESSEES = 25
JOURS_PROCEDURE = 60
PAUSE_SECONDES = 0.15          # l'API accepte 7 appels par seconde
TAILLE_PAGE_BODACC = 100
LONGUEUR_NOM_MINI = 6
LONGUEUR_MOT_ABREGE = 5
NB_CONTRATS_INCOMPLETS = 12
AGENCES = ["Paris Ouest", "Paris Est", "Créteil", "Cergy", "Évry"]

# activité (code NAF) -> matériel financé, typique du crédit-bail
SECTEURS = {
    "41.20B": "Engin de chantier", "43.12A": "Engin de chantier", "43.99C": "Engin de chantier",
    "43.21A": "Véhicule utilitaire", "43.22A": "Véhicule utilitaire", "45.20A": "Véhicule utilitaire",
    "49.41A": "Poids lourd", "49.41B": "Poids lourd",
    "86.23Z": "Matériel médical", "75.00Z": "Matériel médical",
    "56.10A": "Équipement de cuisine", "56.10C": "Équipement de cuisine",
    "25.62B": "Machine-outil", "18.12Z": "Machine-outil",
    "62.02A": "Informatique", "69.20Z": "Informatique",
}
# hypothèses de simulation (pas des statistiques réelles) :
# type, décote par an, montant mini, montant maxi, durées possibles (mois)
REF_MATERIEL = [
    ("Véhicule utilitaire", 0.20, 18000, 55000, (36, 48, 60)),
    ("Poids lourd", 0.15, 60000, 160000, (48, 60, 72)),
    ("Engin de chantier", 0.12, 35000, 180000, (48, 60, 72)),
    ("Matériel médical", 0.18, 15000, 120000, (36, 48, 60)),
    ("Équipement de cuisine", 0.25, 8000, 60000, (36, 48)),
    ("Machine-outil", 0.10, 40000, 250000, (60, 72, 84)),
    ("Informatique", 0.33, 5000, 40000, (24, 36)),
]
MATERIEL = {ligne[0]: ligne for ligne in REF_MATERIEL}
# part des clients touchés par chaque type d'erreur
PLAN_ERREURS = [("format", 0.05), ("siret", 0.02), ("chiffre_faux", 0.025), ("inversion", 0.015),
                ("vide", 0.015), ("siren_autre_client", 0.01)]
PART_DOUBLONS = 0.02
PART_NOMS_VARIANTES = 0.25     # nom écrit autrement (majuscules, forme juridique...)
PART_NOMS_FAUTES = 0.30        # nom avec une faute de saisie
# seuils de tirage des variantes et des fautes (probabilités cumulées)
VARIANTE_TITRE, VARIANTE_FORME, VARIANTE_ABREGE = 0.35, 0.60, 0.80
FAUTE_LETTRE, FAUTE_INVERSION, FAUTE_MOT = 0.30, 0.55, 0.80
PILE_OU_FACE = 0.5


def fiche(entreprise, origine):
    """Garde les champs utiles d'une entreprise."""
    siege = entreprise.get("siege") or {}
    return {"siren": entreprise["siren"], "siret_siege": siege.get("siret") or "",
            "nom": (entreprise.get("nom_raison_sociale") or entreprise.get("nom_complet") or "").strip(),
            "naf": entreprise.get("activite_principale") or "", "code_postal": siege.get("code_postal") or "",
            "ville": siege.get("libelle_commune") or "", "nature_juridique": entreprise.get("nature_juridique") or "",
            "date_creation": entreprise.get("date_creation") or "", "origine": origine}


def entreprises_saines():
    """Des PME actives d'Île-de-France, dans les secteurs du crédit-bail."""
    trouvees = {}
    for naf in SECTEURS:
        for departement in DEPARTEMENTS:
            params = {"activite_principale": naf, "departement": departement, "etat_administratif": "A",
                      "nature_juridique": NATURES, "tranche_effectif_salarie": TRANCHES,
                      "per_page": NB_PAR_REQUETE, "page": 1}
            reponse = appeler_api(URL_ENTREPRISES, params)
            for entreprise in reponse["results"]:
                code_postal = (entreprise.get("siege") or {}).get("code_postal") or ""
                if code_postal[:2] in DEPARTEMENTS:        # siège en Île-de-France
                    trouvees[entreprise["siren"]] = fiche(entreprise, "saine")
            time.sleep(PAUSE_SECONDES)
        print(f"  {naf} : {len(trouvees)} entreprises")
    return trouvees


def entreprises_en_procedure(nb_max):
    """Des sociétés d'Île-de-France entrées en procédure collective ces 60 derniers jours."""
    depuis = AUJOURDHUI - timedelta(days=JOURS_PROCEDURE)
    departements = ", ".join(f'"{d}"' for d in DEPARTEMENTS)
    sirens = []
    for decalage in range(0, 6 * TAILLE_PAGE_BODACC, TAILLE_PAGE_BODACC):
        filtre = (f'familleavis="collective" and dateparution>="{depuis}" '
                  f'and numerodepartement in ({departements}) and jugement like "ouverture"')
        params = {"select": "registre,jugement", "where": filtre, "order_by": "dateparution desc",
                  "limit": TAILLE_PAGE_BODACC, "offset": decalage}
        reponse = appeler_api(URL_BODACC, params)
        for annonce in reponse["results"]:
            nature = json.loads(annonce.get("jugement") or "{}").get("nature", "")
            registres = [r for r in (annonce.get("registre") or []) if r.isdigit() and len(r) == LONGUEUR_SIREN]
            if nature.startswith("Jugement d'ouverture") and registres:
                sirens.append(registres[0])
        if len(reponse["results"]) < TAILLE_PAGE_BODACC:
            break
    trouvees = {}
    for siren in dict.fromkeys(sirens):
        reponse = appeler_api(URL_ENTREPRISES, {"q": siren, "per_page": 1})
        time.sleep(PAUSE_SECONDES)
        for entreprise in reponse["results"]:
            if entreprise["siren"] == siren and str(entreprise.get("nature_juridique")) in NATURES.split(","):
                trouvees[siren] = fiche(entreprise, "en_procedure")
        if len(trouvees) >= nb_max:
            break
    print(f"  en procédure : {len(trouvees)} entreprises")
    return trouvees


def entreprises_cessees(nb_max):
    """Des sociétés cessées (pour la règle de cohérence R06)."""
    trouvees = {}
    for naf in list(SECTEURS)[:8]:
        params = {"activite_principale": naf, "departement": "93", "etat_administratif": "C",
                  "nature_juridique": NATURES, "per_page": 10, "page": 1}
        reponse = appeler_api(URL_ENTREPRISES, params)
        time.sleep(PAUSE_SECONDES)
        for entreprise in reponse["results"]:
            trouvees[entreprise["siren"]] = fiche(entreprise, "cessee")
    print(f"  cessées : {len(trouvees)} entreprises")
    return dict(list(trouvees.items())[:nb_max])


def variante_nom(nom, hasard):
    """Une autre façon d'écrire la même raison sociale (pas une erreur)."""
    choix = hasard.random()
    if choix < VARIANTE_TITRE:
        return nom.title()
    if choix < VARIANTE_FORME:
        return ("SARL " if hasard.random() < PILE_OU_FACE else "SAS ") + nom
    if choix < VARIANTE_ABREGE:
        return nom.replace(" ET ", " & ").replace("SOCIETE", "STE").replace("ENTREPRISE", "ENT.")
    return nom.lower()


def faute_de_saisie(nom, ville, hasard):
    """Une faute de saisie dans la raison sociale, comme en fait un commercial pressé."""
    mots = nom.split()
    choix = hasard.random()
    if choix < FAUTE_LETTRE and len(nom) > LONGUEUR_NOM_MINI:                 # une lettre oubliée
        k = hasard.randrange(1, len(nom) - 1)
        return nom[:k] + nom[k + 1:]
    if choix < FAUTE_INVERSION and len(nom) > LONGUEUR_NOM_MINI:                # deux lettres voisines inversées
        k = hasard.randrange(1, len(nom) - 2)
        return nom[:k] + nom[k + 1] + nom[k] + nom[k + 2:]
    if choix < FAUTE_MOT and len(mots) > 1 and len(mots[-1]) > LONGUEUR_MOT_ABREGE:   # dernier mot abrégé
        return " ".join([*mots[:-1], mots[-1][:4] + "."])
    return f"{nom} {ville}" if ville else nom                         # ville collée au nom


def nouveau_contrat(contrats, id_client, type_materiel, hasard, mois_max=None):
    """Ajoute un contrat en cours, démarré il y a 1 mois à (durée - 1) mois."""
    _, _, mini, maxi, durees = MATERIEL[type_materiel]
    duree = hasard.choice(durees)
    debut = AUJOURDHUI - timedelta(days=30 * hasard.randint(1, mois_max or duree - 1))
    contrats.append({"id_contrat": f"K{len(contrats) + 1:06d}", "id_client": id_client,
                     "type_materiel": type_materiel, "montant_finance": int(round(hasard.uniform(mini, maxi), -2)),
                     "date_debut": debut.isoformat(), "duree_mois": duree})


def construire_portefeuille(entreprises, hasard):
    """Un client par entreprise (nom parfois mal saisi), avec 1 à 3 contrats."""
    clients, contrats, verite = [], [], []
    for numero, entreprise in enumerate(entreprises, start=1):
        id_client = f"C{numero:05d}"
        nom = variante_nom(entreprise["nom"], hasard) if hasard.random() < PART_NOMS_VARIANTES else entreprise["nom"]
        if hasard.random() < PART_NOMS_FAUTES:
            nom = faute_de_saisie(nom, entreprise["ville"], hasard)
        entree = AUJOURDHUI - timedelta(days=hasard.randint(200, 3000))
        clients.append({"id_client": id_client, "raison_sociale": nom, "siren_saisi": entreprise["siren"],
                        "code_postal": entreprise["code_postal"], "ville": entreprise["ville"],
                        "date_entree_relation": entree.isoformat(), "agence": hasard.choice(AGENCES)})
        verite.append({"id_client": id_client, "siren_reel": entreprise["siren"], "type_erreur": "aucune",
                       "origine": entreprise["origine"], "client_doublonne": ""})
        type_materiel = SECTEURS.get(entreprise["naf"], hasard.choice(list(MATERIEL)))
        for _ in range(hasard.choice([1, 1, 1, 2, 2, 3])):
            nouveau_contrat(contrats, id_client, type_materiel, hasard)
    return clients, contrats, verite


def chiffre_faux(siren, hasard):
    """Change un chiffre, de façon que la clé de contrôle devienne fausse."""
    while True:
        k = hasard.randrange(LONGUEUR_SIREN)
        faux = siren[:k] + str((int(siren[k]) + hasard.randint(1, 9)) % 10) + siren[k + 1:]
        if not cle_siren_valide(faux):
            return faux


def chiffres_inverses(siren, hasard):
    """Inverse deux chiffres voisins (clé fausse), ou None si aucune inversion ne casse la clé."""
    for k in hasard.sample(range(LONGUEUR_SIREN - 1), LONGUEUR_SIREN - 1):
        inverse = siren[:k] + siren[k + 1] + siren[k] + siren[k + 2:]
        if inverse != siren and not cle_siren_valide(inverse):
            return inverse
    return None


ERREURS = {
    "format": lambda siren, siret, autre, hasard: hasard.choice(
        [f"{siren[:3]} {siren[3:6]} {siren[6:]}", f"{siren[:3]}.{siren[3:6]}.{siren[6:]}", f" {siren}"]),
    "siret": lambda siren, siret, autre, hasard: siret or None,
    "chiffre_faux": lambda siren, siret, autre, hasard: chiffre_faux(siren, hasard),
    "inversion": lambda siren, siret, autre, hasard: chiffres_inverses(siren, hasard),
    "vide": lambda siren, siret, autre, hasard: "",
    "siren_autre_client": lambda siren, siret, autre, hasard: autre(),
}


def injecter_erreurs(clients, verite, entreprises_par_siren, hasard):
    """Abîme le SIREN d'une partie des clients ; renvoie l'ordre de tirage et la position atteinte."""
    par_id = {c["id_client"]: c for c in clients}
    verite_par_id = {v["id_client"]: v for v in verite}
    ids = [c["id_client"] for c in clients]
    hasard.shuffle(ids)
    position = 0
    for type_erreur, part in PLAN_ERREURS:
        nombre = round(len(clients) * part)
        for id_client in ids[position:position + nombre]:
            client = par_id[id_client]
            siren = client["siren_saisi"]
            nouveau = ERREURS[type_erreur](siren, entreprises_par_siren[siren]["siret_siege"],
                                           lambda: par_id[hasard.choice(ids[-200:])]["siren_saisi"], hasard)
            if nouveau is not None:
                client["siren_saisi"] = nouveau
                verite_par_id[id_client]["type_erreur"] = type_erreur
        position += nombre
    return ids, position


def copie_doublon(client, verite_client, nouveau, hasard):
    """Le client recréé sous un nouveau numéro, et sa ligne de vérité terrain."""
    nom = faute_de_saisie(variante_nom(client["raison_sociale"].upper(), hasard), client["ville"], hasard)
    entree = AUJOURDHUI - timedelta(days=hasard.randint(30, 180))
    copie = {**client, "id_client": nouveau, "raison_sociale": nom, "date_entree_relation": entree.isoformat()}
    verite = {"id_client": nouveau, "siren_reel": verite_client["siren_reel"], "type_erreur": "doublon",
              "origine": verite_client["origine"], "client_doublonne": client["id_client"]}
    return copie, verite


def ajouter_doublons(portefeuille, tirage, hasard):
    """Le même client créé une 2e fois, avec un nom un peu différent."""
    clients, contrats, verite = portefeuille
    ids, position = tirage
    par_id = {c["id_client"]: c for c in clients}
    verite_par_id = {v["id_client"]: v for v in verite}
    for id_client in ids[position:position + round(len(par_id) * PART_DOUBLONS)]:
        nouveau = f"C{len(clients) + 1:05d}"
        copie, ligne_verite = copie_doublon(par_id[id_client], verite_par_id[id_client], nouveau, hasard)
        clients.append(copie)
        verite.append(ligne_verite)
        type_materiel = next(k["type_materiel"] for k in contrats if k["id_client"] == id_client)
        nouveau_contrat(contrats, nouveau, type_materiel, hasard, mois_max=6)


def assembler(toutes, hasard):
    """Construit le portefeuille, puis y met les erreurs, les doublons et les contrats incomplets."""
    entreprises = list(toutes.values())
    hasard.shuffle(entreprises)
    clients, contrats, verite = construire_portefeuille(entreprises, hasard)
    tirage = injecter_erreurs(clients, verite, toutes, hasard)
    ajouter_doublons((clients, contrats, verite), tirage, hasard)
    for indice in hasard.sample(range(len(contrats)), NB_CONTRATS_INCOMPLETS):   # trous pour la règle R09
        contrat = contrats[indice]
        contrat[hasard.choice(["montant_finance", "date_debut"])] = ""
    return clients, contrats, verite


def ecrire(chemin, lignes):
    """Écrit une liste de dictionnaires en CSV."""
    chemin.parent.mkdir(exist_ok=True)
    with open(chemin, "w", newline="", encoding="utf-8") as fichier:
        writer = csv.DictWriter(fichier, fieldnames=list(lignes[0]))
        writer.writeheader()
        writer.writerows(lignes)
    print(f"  {chemin.relative_to(DOSSIER)} : {len(lignes)} lignes")


def main():
    """Fabrique et écrit le portefeuille simulé."""
    # hasard de simulation, sans enjeu de sécurité
    hasard = random.Random(GRAINE)  # nosec B311
    print("1. Entreprises saines")
    saines = entreprises_saines()
    print("2. Entreprises en procédure collective")
    en_procedure = entreprises_en_procedure(NB_EN_PROCEDURE)
    print("3. Entreprises cessées")
    cessees = entreprises_cessees(NB_CESSEES)

    clients, contrats, verite = assembler({**saines, **cessees, **en_procedure}, hasard)

    print("4. Écriture des fichiers")
    clients.sort(key=lambda c: c["id_client"])
    ecrire(DOSSIER / "donnees" / "clients_brut.csv", clients)
    ecrire(DOSSIER / "donnees" / "contrats.csv", contrats)
    ecrire(DOSSIER / "donnees" / "ref_materiel.csv",
           [{"type_materiel": t, "decote_annuelle": d, "montant_mini": a, "montant_maxi": b}
            for t, d, a, b, _ in REF_MATERIEL])
    ecrire(DOSSIER / "donnees_mesure" / "verite_terrain.csv", verite)


if __name__ == "__main__":
    main()
