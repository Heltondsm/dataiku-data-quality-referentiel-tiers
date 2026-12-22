# 🏦 Data Quality d'un référentiel tiers en crédit-bail : remédiation et détection des défaillances

![Dataiku](https://img.shields.io/badge/Dataiku-15.3-2AB1AC?style=flat-square&logo=dataiku&logoColor=white)
![Python](https://img.shields.io/badge/Python-3.12-3776AB?style=flat-square&logo=python&logoColor=white)
![SQL](https://img.shields.io/badge/SQL-4479A1?style=flat-square&logo=postgresql&logoColor=white)
![API SIRENE](https://img.shields.io/badge/API-SIRENE-0f62fe?style=flat-square)
![BODACC](https://img.shields.io/badge/Open%20data-BODACC-0f62fe?style=flat-square)
![Qualité du code](https://img.shields.io/badge/Pylint-10%2F10-22c55e?style=flat-square)

Un loueur de matériel professionnel (crédit-bail) suit **1 788 clients** pour **118,7 M€ d'encours**. Quand un client entre en redressement ou en liquidation, il a **deux mois** pour déclarer sa créance au mandataire. Encore faut-il le savoir : avec un référentiel clients mal tenu (SIREN faux, doublons, noms mal saisis), une partie du portefeuille est tout simplement invisible. **J'ai construit dans Dataiku une chaîne qui corrige le référentiel, croise chaque client avec les annonces du BODACC et sort chaque matin la liste des créances à déclarer en premier : 99 % de l'encours devient surveillable, contre 93,8 % au départ.**

---

## 📖 Contexte

Le service risque d'un loueur en crédit-bail (cas fictif, portefeuille simulé à partir de données publiques réelles) se pose trois questions :

| # | La question | Ce qui y répond |
|---|---|---|
| 1 | Notre référentiel clients est-il assez fiable pour surveiller le portefeuille ? | 12 règles de qualité, mesurées en clients **et** en part d'encours |
| 2 | Quels clients corriger en premier ? | une liste de remédiation classée par encours, avec le SIREN proposé |
| 3 | Quels clients sont en procédure collective, et combien de jours reste-t-il pour déclarer ? | le croisement avec le BODACC, l'exposition nette et le délai restant |

---

## 🎯 Ce que j'ai fait

1. **Défini 12 règles de qualité** rangées en 5 dimensions (exhaustivité, exactitude, cohérence, unicité, fraîcheur), chacune documentée dans un **dictionnaire des règles** avec son seuil et son propriétaire (`donnees/dictionnaire_regles.csv`).
2. **Contrôlé chaque client contre l'annuaire SIRENE** (API Recherche d'entreprises) : format du SIREN, clé de Luhn, entreprise cessée, nom incohérent, doublons.
3. **Proposé une correction pour chaque client mal identifié** : recherche de candidats par le nom et la commune, rapprochement approximatif (Fuzzy join, distance de Levenshtein), puis choix du meilleur candidat.
4. **Bloqué la chaîne** si la part d'encours surveillable passe sous le seuil (contrôle bloquant codé dans la recette Python).
5. **Croisé le portefeuille avec le BODACC** : jugements d'ouverture et liquidations, date limite de déclaration de créance, exposition nette (encours moins la valeur de revente du matériel).
6. **Construit une watchlist par règles explicables** (entreprise cessée, radiation, vente du fonds, changement de dirigeant, comptes non déposés), plutôt qu'un score opaque.
7. **Historisé les indicateurs** à chaque passage, pour suivre la qualité dans le temps.
8. **Mesuré la remédiation** contre les erreurs cachées dans le portefeuille simulé.
9. **Publié un tableau de bord de pilotage du risque** dans Dataiku : 5 indicateurs clés et deux listes « à déclarer en premier » et « à corriger en premier ».

---

## 🔍 Résultats clés

### 1️⃣ 99 % de l'encours surveillable, contre 93,8 % au départ

| Indicateur | Résultat |
|---|---|
| Clients contrôlés | **1 788** (118,7 M€ d'encours) |
| Part de l'encours surveillable (règle R12) | **93,8 % → 99,0 %** |
| Clients à corriger | **115**, dont **94** avec un SIREN proposé automatiquement |
| Doublons repérés | **35** |

### 2️⃣ 100 créances à déclarer avant la date limite

| Indicateur | Résultat |
|---|---|
| Clients entrés en procédure collective sur 24 mois | **180** |
| Créances encore dans le délai de déclaration | **100** |
| Clients retrouvés **grâce à la remédiation** (invisibles avant correction) | **8** |
| Exposition nette des clients en procédure | **1,84 M€** |
| Clients sous surveillance (watchlist) | **279**, pour 16,6 M€ d'encours |

### 3️⃣ Une détection mesurée, pas supposée

Le portefeuille simulé contient 272 erreurs cachées, que la chaîne ne connaît pas.

| Mesure | Résultat |
|---|---|
| Erreurs réidentifiées | **249 sur 272 (91,5 %)** |
| SIREN proposés à tort | **3** |
| Fausses alertes sur les clients propres | **1 sur 1 516** |

---

## 🧱 Le Flow Dataiku

| Zone | Recettes |
|---|---|
| Collecte | `recette_1_collecter_sirene.py` (API Recherche d'entreprises), `recette_4_collecter_bodacc.py` (BODACC, par lots) |
| Qualité | `recette_2_controles_qualite.py` (12 règles, contrôle bloquant) |
| Remédiation | `recette_3_chercher_candidats.py`, Fuzzy join, `recette_3c_garder_meilleur_candidat.py` (secours : `recette_3b`) |
| Surveillance | `recette_5_watchlist.py`, recettes visuelles (Top N, Join, Prepare) pour les délais de déclaration |
| Pilotage | `recette_6_indicateurs_hebdo.py` (historique en mode ajout), tableau de bord |
| Preuve | `recette_7_mesurer_remediation.py` |

Le code commun est dans `code_recettes/bibliotheque/outils_referentiel.py` (normalisation des noms, clé de Luhn, appels d'API). Tout le code passe **Pylint 10/10**, Ruff et Bandit sans remarque.

---

## 🚀 Reproduire le projet

1. Générer le portefeuille simulé : `python simulation/generer_portefeuille.py` (il interroge l'annuaire public des entreprises et écrit les fichiers dans `donnees/` et `donnees_mesure/`).
2. Dans Dataiku (Free Edition suffit), importer `donnees/*.csv` en gardant `siren_saisi` et `code_postal` en texte.
3. Créer la bibliothèque `outils_referentiel.py` (Libraries, python), puis une recette Python par fichier de `code_recettes/`.
4. Lancer « Build all ».

Les clients et les contrats ne sont pas publiés : ce sont de vraies entreprises (données publiques) associées à des contrats et des erreurs inventés. Le script les régénère à l'identique.

---

## 🔐 Données et RGPD

Toutes les sources sont publiques (annuaire des entreprises, BODACC). Le portefeuille, les contrats et les erreurs sont simulés. Les entrepreneurs individuels étant des personnes physiques, leurs données ne servent qu'à la finalité de surveillance du risque de crédit et ne sont pas publiées.

---

**Helton Dos Santos Moreira** · Data Analyst · [heltondsm.github.io](https://heltondsm.github.io/) · [LinkedIn](https://www.linkedin.com/in/helton-dsm-data)
