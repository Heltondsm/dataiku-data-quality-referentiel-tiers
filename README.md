# 🏦 Data Quality et risque de crédit : fiabiliser un référentiel clients sous Dataiku

![Dataiku](https://img.shields.io/badge/Dataiku-15.3-2AB1AC?style=flat-square&logo=dataiku&logoColor=white)
![Python](https://img.shields.io/badge/Python-3.12-3776AB?style=flat-square&logo=python&logoColor=white)
![SQL](https://img.shields.io/badge/SQL-DuckDB-4479A1?style=flat-square&logo=duckdb&logoColor=white)
![Pandas](https://img.shields.io/badge/Pandas-150458?style=flat-square&logo=pandas&logoColor=white)
![Data Quality](https://img.shields.io/badge/Data_Quality-12_règles-22c55e?style=flat-square)
![API SIRENE](https://img.shields.io/badge/API-SIRENE-0f62fe?style=flat-square)
![BODACC](https://img.shields.io/badge/Open_data-BODACC-0f62fe?style=flat-square)
![Status](https://img.shields.io/badge/Status-Completed-22c55e?style=flat-square)

Un loueur de matériel professionnel (crédit-bail) suit **1 788 clients** pour **118,7 M€ d'encours**. Quand un client part en redressement ou en liquidation, il a **deux mois** pour déclarer sa créance. Avec un SIREN faux dans le fichier clients, personne ne voit passer l'annonce. **J'ai construit dans Dataiku une chaîne qui contrôle le référentiel, propose le bon SIREN et croise chaque client avec les annonces légales : une fois ces SIREN validés, 99 % de l'encours peut être surveillé, contre 93,8 % au départ. 100 créances à déclarer ressortent avec leur date limite.**

![Tableau de bord Dataiku pour le responsable risque : encours surveillable, clients à corriger, créances à déclarer, exposition nette, clients surveillés](captures/01-pilotage-risque.png)

**Aller directement à :** [la chaîne en 8 étapes](#-la-chaîne-en-8-étapes) · [les résultats](#-résultats-clés) · [les recommandations](#-conclusion-et-recommandations) · [les 12 règles et mes choix](docs/REGLES_ET_DECISIONS.md)

---

## 📖 Contexte

Le service risque d'un loueur en crédit-bail (cas fictif, portefeuille simulé à partir de vraies entreprises) se pose trois questions :

| # | La question | Ce qui y répond |
|---|---|---|
| 1 | Peut-on faire confiance à notre fichier clients pour surveiller le portefeuille ? | 12 règles de qualité, mesurées en clients **et** en euros d'encours |
| 2 | Quels clients corriger en premier ? | une liste de remédiation classée par encours, avec le SIREN proposé |
| 3 | Qui est en procédure collective, et combien de jours reste-t-il pour déclarer ? | le croisement avec le BODACC, l'exposition nette et le délai restant |

---

## 🎯 Ce que j'ai fait

1. **Écrit un dictionnaire de 12 règles de qualité**, chacune avec sa définition, son seuil et l'équipe responsable.
2. **Contrôlé chaque client dans SIRENE**, l'annuaire officiel des entreprises, par API.
3. **Proposé un SIREN pour 94 des 115 clients mal identifiés**, par rapprochement approximatif des noms (Fuzzy join).
4. **Bloqué la chaîne quand les données ne sont pas assez bonnes** : elle s'arrête et dit quelle règle a échoué.
5. **Croisé le portefeuille avec 3 897 annonces du BODACC** pour sortir les procédures, les dates limites et l'argent exposé.
6. **Construit une watchlist** des clients qui montrent un signal d'alerte avant toute procédure.
7. **Livré 4 tableaux de bord**, un par équipe : risque, référentiel, recouvrement, contrôle.
8. **Mesuré la fiabilité de la chaîne** sur 272 erreurs cachées : 249 retrouvées.
9. **Recalculé les chiffres clés en SQL**, en dehors de Dataiku : mêmes résultats, à l'euro près.

---

## 🧱 La chaîne en 8 étapes

Le Flow compte **24 recettes : 16 visuelles et 8 en Python**. J'ai pris une recette visuelle quand elle suffisait, et Python pour les API et les règles de contrôle.

![Le Flow Dataiku complet, découpé en 8 zones](captures/02-flow-dataiku.png)

### 1 · Sources

Les clients, les contrats, la table du matériel et le dictionnaire des règles. Pour changer un seuil, on modifie une ligne du dictionnaire, pas le code.

<img src="captures/zones/zone_1_sources.png" alt="Zone Sources : contrats, clients_brut, ref_materiel, dictionnaire_regles" width="260">

### 2 · Préparation

Je nettoie les noms et les SIREN, puis je calcule pour chaque contrat ce que le client doit encore et ce que vaut le matériel à la revente. Un regroupement donne une ligne par client.

![Zone Préparation : jointure, nettoyage et regroupement des contrats par client](captures/zones/zone_2_preparation.png)

### 3 · Collecte SIRENE

Une recette Python récupère 1 639 fiches officielles par API : nom, état actif ou cessé, dates.

<img src="captures/zones/zone_3_collecte_sirene.png" alt="Zone Collecte SIRENE : appel de l'API puis nettoyage" width="480">

### 4 · Contrôles qualité

Les 12 règles passent sur chaque client : SIREN vide, clé de contrôle fausse, entreprise cessée, nom qui ne correspond pas, doublon, etc. J'obtiens trois tables : le statut de chaque client, la liste des anomalies et le résultat de chaque règle.

<img src="captures/zones/zone_4_controles_qualite.png" alt="Zone Contrôles qualité : une recette Python, trois sorties" width="420">

Trois règles peuvent arrêter la chaîne. Les résultats sont écrits **avant** l'arrêt, pour savoir tout de suite ce qui a bloqué :

```python
# on écrit d'abord, pour garder la trace de ce qui a fait échouer
dataiku.Dataset("clients_qualifies").write_with_schema(df[COLONNES_SORTIE])
dataiku.Dataset("anomalies").write_with_schema(lister_anomalies(df, regles))
dataiku.Dataset("qualite_par_regle").write_with_schema(qualite)

echecs = qualite[qualite["statut"] == "KO"]
if len(echecs) > 0:
    raise ControleBloquantError("CONTRÔLE BLOQUANT : " + " ; ".join(
        f"{r.code_regle} {r.libelle} = {r.valeur_mesuree} (seuil {r.seuil})" for r in echecs.itertuples()))
```

### 5 · Remédiation

Pour les 115 clients mal identifiés, je cherche des candidats dans SIRENE : d'abord avec le nom et le code postal, puis avec le nom seul, puis avec le mot le plus long du nom. Un Fuzzy join (distance de Levenshtein, 30 % d'écart maximum) compare les noms et je garde le candidat le plus proche. La chaîne propose, une personne valide.

![Zone Remédiation : recherche de candidats, Fuzzy join, meilleur candidat, référentiel corrigé](captures/zones/zone_5_remediation.png)

### 6 · Détection BODACC

Je lis 24 mois d'annonces légales avec les SIREN corrigés. Pour chaque client en procédure, je garde le jugement le plus récent, puis je calcule :

| Calcul | Règle |
|---|---|
| Date limite | date de parution de l'annonce + 2 mois |
| Exposition nette | encours − 70 % de la valeur du matériel, jamais sous zéro |
| Statut | délai dépassé, urgent (15 jours ou moins) ou à traiter |

![Zone Détection BODACC : annonces, procédures ouvertes, clients en procédure](captures/zones/zone_6_detection_bodacc.png)

### 7 · Watchlist et pilotage

Je repère les clients à surveiller avant une procédure : entreprise cessée, radiation, vente du fonds, changement de dirigeant, comptes non déposés. Chaque alerte dit pourquoi le client est là. Les indicateurs sont gardés à chaque passage pour suivre l'évolution.

<img src="captures/zones/zone_7_watchlist_pilotage.png" alt="Zone Watchlist et pilotage : alertes, priorités et historique des indicateurs" width="460">

### 8 · Mesure finale

Je compare le résultat aux 272 erreurs que j'avais cachées au départ.

<img src="captures/zones/zone_8_mesure_finale.png" alt="Zone Mesure finale : comparaison avec les erreurs cachées" width="300">

---

## 🔍 Résultats clés

Chiffres du passage du 22/12/2026.

### 1️⃣ De 93,8 % à 99 % de l'encours surveillable

**94 clients** repartent avec un SIREN proposé, pour **6,15 M€ d'encours** que le service risque ne pouvait pas suivre. Une fois ces SIREN validés, 99 % de l'encours est couvert. Les 21 autres clients partent en traitement manuel, et **35 doublons** sont prêts à être fusionnés.

![Tableau de bord Qualité et remédiation : avant, après, et poids de chaque erreur](captures/03-qualite-remediation.png)

### 2️⃣ 100 créances encore à temps, pour 1,06 M€

Sur 24 mois, **180 clients** sont entrés en procédure collective, pour **1,84 M€ d'exposition nette**. Pour **100** d'entre eux, le délai de déclaration court encore. **8 clients** en procédure ont été trouvés grâce à la correction de leur SIREN, dont **5 encore dans les délais** : la remédiation passe donc avant le BODACC dans la chaîne.

![Tableau de bord Recouvrement : exposition nette par statut de délai](captures/04-recouvrement.png)

### 3️⃣ 279 clients à surveiller avant la procédure

La watchlist couvre **16,6 M€ d'encours**. Les signaux sont classés en fort, moyen et faible, pour commencer par les bons dossiers.

![Clients sous surveillance, par signal d'alerte](captures/05-watchlist.png)

### 4️⃣ 249 erreurs cachées sur 272 retrouvées

| Mesure | Résultat |
|---|---|
| Clients avec une erreur qui retrouvent leur vrai SIREN | **249 sur 272 (91,5 %)** |
| Doublons, erreurs de format et SIRET saisis à la place du SIREN | **100 %** |
| SIREN proposés justes | **91 sur 94** |
| Fausses alertes sur les clients sans erreur | **1 sur 1 516** |

![Tableau de bord Méthode et preuve : part des erreurs retrouvées par type](captures/06-methode-preuve.png)

### 5️⃣ Les chiffres clés recalculés en SQL

Cinq requêtes repartent des contrats, du référentiel et des annonces pour recalculer les résultats hors de Dataiku. Tout concorde : doublons, encours surveillable, créances par délai et exposition nette.

```sql
-- extrait de sql/4_creances_par_delai.sql
with creances as (
    select
        r.id_client,
        greatest(0, e.encours - e.valeur_revente) as exposition_nette,
        date_diff('day', p.date_passage,
            cast(b.date_parution as date) + interval 2 month) as jours_restants
    from referentiel_corrige as r
    join procedures_ouvertes as b on b.siren = r.siren_retenu
    join encours_client as e on e.id_client = r.id_client
    cross join passage as p
)
select
    case
        when jours_restants < 0 then '3. délai dépassé'
        when jours_restants <= 15 then '1. urgent'
        else '2. à traiter'
    end as statut,
    count(*) as nb_clients,
    sum(exposition_nette) as exposition_nette
from creances
group by statut
order by statut;
```

| Statut | Clients | Exposition nette |
|---|---|---|
| Urgent (15 jours ou moins) | 2 | 117 504 € |
| À traiter | 98 | 943 160 € |
| Délai dépassé | 80 | 775 753 € |

Le SQL montre aussi où agir en premier : **10 clients pèsent 28 % de l'encours à corriger**, et les agences **Cergy et Paris Ouest** portent **53 % de l'exposition nette**.

---

## 💡 Conclusion et recommandations

> **Valider 94 SIREN suffit à rendre 99 % de l'encours surveillable. La correction a déjà fait ressortir 8 clients en procédure, dont 5 encore dans les délais.**

1. **Traiter les créances par date limite.** Au passage du 22/12/2026, 2 étaient urgentes (échéances les 22 et 23/12, dont une exposition de 117 504 €) et 98 à traiter ensuite.
2. **Corriger d'abord les 10 plus gros dossiers** : ils pèsent 28 % de l'encours à corriger, et 8 ont déjà un SIREN proposé.
3. **Contrôler le SIREN dès la saisie** : la clé de contrôle repère 68 fautes de frappe, un blocage dans le formulaire les éviterait.
4. **Appeler les clients en alerte forte** de la watchlist avant de leur accorder un nouveau contrat.

---

## 🧪 Données réelles et données simulées

| Réel | Simulé |
|---|---|
| les entreprises (annuaire SIRENE) | les contrats et les montants |
| les annonces légales (BODACC) | les 272 erreurs de saisie |

Les listes de clients et de contrats ne sont pas publiées : elles associent de vraies entreprises à des contrats inventés. Un entrepreneur individuel est une personne physique, ses données servent donc uniquement au suivi du risque de crédit (RGPD).

---

## 🛠️ Technologies utilisées

- **Dataiku DSS 15.3** : Flow en 8 zones, recettes Prepare, Join, Fuzzy join, Group, Top N et Python, 4 tableaux de bord, wiki du projet
- **Python 3.12** (Pandas) : appels d'API, règles de contrôle, watchlist, mesure de fiabilité
- **SQL** (DuckDB) : 5 requêtes de contrôle, avec CTE, jointures et fonctions de fenêtre
- **API Recherche d'entreprises** (SIRENE) et **API BODACC** : données publiques

---

## 🚀 Lancer le projet

1. Générer le portefeuille : `python simulation/generer_portefeuille.py`. Le script interroge les API publiques et écrit les fichiers dans `donnees/` et `donnees_mesure/`.
2. Dans Dataiku (la Free Edition suffit), importer les fichiers en gardant `siren_saisi` et `code_postal` en texte.
3. Ajouter `outils_referentiel.py` dans la bibliothèque Python du projet, puis créer les recettes dans l'ordre des 8 zones.
4. Lancer **Build all** depuis le Flow.
5. Pour les contrôles SQL : exporter en CSV les 4 tables citées dans `sql/lancer_requetes.py` vers `export_dataiku/`, puis `pip install duckdb` et `python sql/lancer_requetes.py`.

Les annonces et l'annuaire changent chaque jour : les chiffres bougent un peu d'un passage à l'autre.

---

## 📂 Structure du projet

```
.
├── code_recettes/
│   ├── bibliotheque/outils_referentiel.py      # noms, clé de Luhn, appels d'API
│   ├── recette_1_collecter_sirene.py           # zone 3
│   ├── recette_2_controles_qualite.py          # zone 4 : 12 règles, contrôle bloquant
│   ├── recette_3_chercher_candidats.py         # zone 5
│   ├── recette_3b_secours_choisir_candidat.py  # zone 5 : variante tout en Python
│   ├── recette_3c_garder_meilleur_candidat.py  # zone 5
│   ├── recette_4_collecter_bodacc.py           # zone 6
│   ├── recette_5_watchlist.py                  # zone 7
│   ├── recette_6_indicateurs_hebdo.py          # zone 7
│   └── recette_7_mesurer_remediation.py        # zone 8
├── sql/                                        # 5 requêtes de contrôle et leur lanceur
├── donnees/                                    # dictionnaire des règles, table du matériel
├── simulation/generer_portefeuille.py          # création du portefeuille
├── docs/REGLES_ET_DECISIONS.md                 # les 12 règles et mes choix
└── captures/                                   # Flow et tableaux de bord
```

**Sources :** [Recherche d'entreprises](https://recherche-entreprises.api.gouv.fr/docs/) · [BODACC](https://www.bodacc.fr/)

---

## 📈 Compétences démontrées

### Data Quality
- ✅ Dictionnaire de 12 règles sur 5 dimensions, avec seuils et équipes responsables
- ✅ Contrôles bloquants, suivi des anomalies, qualité mesurée en part d'encours

### Référentiel clients et remédiation
- ✅ Rapprochement avec une source officielle, détection des doublons
- ✅ Fuzzy matching et liste de corrections classée par enjeu financier

### Risque de crédit
- ✅ Procédures collectives, délais de déclaration de créance, exposition nette
- ✅ Watchlist par règles, chaque alerte expliquée

### Dataiku et Python
- ✅ Flow documenté de 24 recettes, visuelles et Python, avec une bibliothèque commune
- ✅ Collecte de données publiques par API

### SQL
- ✅ Contrôle indépendant des résultats : CTE, jointures, agrégations, fonctions de fenêtre

### Restitution
- ✅ 4 tableaux de bord, chacun pour une équipe et une question

---

## 📧 Contact

**Helton Dos Santos Moreira**
Data Analyst | Certifié Dataiku [Core Designer](https://verify.skilljar.com/c/nokssj7tigr5) et [Advanced Designer](https://verify.skilljar.com/c/o7rjekahawpj)

- 📧 Email : heltonmail8@gmail.com
- 💼 LinkedIn : [in/helton-dsm-data](https://linkedin.com/in/helton-dsm-data)
- 🐙 GitHub : [Heltondsm](https://github.com/Heltondsm)
- 🌐 Portfolio : [heltondsm.github.io](https://heltondsm.github.io/)

---

## 🔗 Autres projets

- [Pilotage financier d'une PME](https://github.com/Heltondsm/pilotage-financier-pme), Airflow, dbt, BigQuery et Power BI, trésorerie prévue à 4,8 % près à 30 jours, assistant IA testé sur 48 questions
- [CRM data et agents IA : centraliser opportunités, contacts et échanges](https://github.com/Heltondsm/crm-data-agents-ia), PostgreSQL alimenté par des API, collecte Python planifiée, testé automatiquement à chaque push
- [Tableau de bord Power BI : portefeuille de projets](https://github.com/Heltondsm/powerbi-portefeuille-projets-rls), 104 projets dans 52 pays, sécurité au niveau des lignes sur 3 rôles, 25 mesures DAX
- [Audit de la qualité des données d'un catalogue e-commerce](https://github.com/Heltondsm/python-audit-donnees-catalogue), 3 sources réconciliées, 9 anomalies, 276 859 € de stock valorisé
- [Détection de faux billets : 4 modèles comparés, une application livrée](https://github.com/Heltondsm/python-detection-faux-billets), régression logistique à 98 faux sur 100 et aucun vrai billet bloqué

---

**Projet réalisé en décembre 2026**
