# Les 12 règles de qualité et mes choix

[← Retour au projet](../README.md)

## Les 12 règles

Chaque règle a une définition, un seuil quand elle est bloquante, et une équipe responsable. La source est [`donnees/dictionnaire_regles.csv`](../donnees/dictionnaire_regles.csv).

| Règle | Dimension | Ce qu'elle vérifie | Responsable | Clients touchés |
|---|---|---|---|---|
| R01 | Exhaustivité | **SIREN vide** : le client n'a aucun SIREN saisi | Équipe référentiel | 26 |
| R02 | Exactitude | **Format de SIREN invalide** : après nettoyage le numéro n'a ni 9 chiffres (SIREN) ni 14 chiffres (SIRET) | Équipe référentiel | 0 |
| R03 | Exactitude | **SIRET saisi à la place du SIREN** : 14 chiffres saisis : on garde les 9 premiers (correction automatique) | Équipe référentiel | 35 |
| R04 | Exactitude | **Clé de contrôle fausse** : le SIREN a 9 chiffres mais ne respecte pas l'algorithme de Luhn (faute de frappe) | Équipe référentiel | 68 |
| R05 | Exactitude | **SIREN inconnu de SIRENE** : le SIREN a une clé valide mais n'existe pas dans SIRENE | Équipe référentiel | 0 |
| R06 | Cohérence | **Entreprise cessée** : le client a un contrat en cours mais l'entreprise est cessée dans SIRENE | Risque de crédit | 29 |
| R07 | Cohérence | **Nom incohérent avec SIRENE** : la raison sociale saisie ne ressemble pas au nom SIRENE du SIREN saisi (SIREN d'une autre entreprise) | Équipe référentiel | 19 |
| R08 | Unicité | **Doublon client** : le même SIREN porte plusieurs numéros clients pour la même entreprise | Équipe référentiel | 35 |
| R09 | Exhaustivité | **Contrat incomplet** : un contrat du client n'a pas de montant ou pas de date de début | Back-office contrats | 12 |
| R10 | Fraîcheur | **Données SIRENE trop anciennes** : la dernière collecte SIRENE date de plus de N jours | Équipe data | mesure globale |
| R11 | Exactitude | **SIREN mal formaté** : espaces ou points dans le SIREN (correction automatique) | Équipe référentiel | 62 |
| R12 | Exhaustivité | **Part de l'encours surveillable** : part de l'encours portée par des clients identifiés par un SIREN vérifié | Risque de crédit | mesure globale |

![Le dictionnaire des règles dans Dataiku](../captures/07-dictionnaire-regles.png)

## Les 3 règles qui arrêtent la chaîne

| Règle | Seuil | Résultat du 22/12/2026 |
|---|---|---|
| R09 Contrats incomplets | 2 % des clients maximum | 0,67 % |
| R10 Âge des données SIRENE | 7 jours maximum | 0 jour |
| R12 Encours surveillable | 85 % minimum | 93,8 % |

Si une de ces règles échoue, la recette s'arrête en erreur et la suite ne tourne pas. Les résultats du contrôle sont écrits avant l'arrêt, pour savoir quelle règle a bloqué.

![Le résultat de chaque règle dans Dataiku](../captures/08-resultat-par-regle.png)

## Mes choix, et pourquoi

**Mesurer en euros, pas seulement en nombre de clients.** Une erreur sur un client à 400 000 € compte plus que dix erreurs sur des petits dossiers. La liste de corrections est donc classée par encours.

**Fuzzy join réglé à 30 %.** Deux noms sont rapprochés si 30 % des lettres au maximum sont différentes. Je préfère laisser une fiche sans proposition plutôt que d'accepter un nom trop éloigné. Résultat : 94 SIREN proposés, dont 3 à tort.

**La chaîne propose, une personne valide.** Un SIREN proposé reste marqué « proposé par la remédiation ». Les 21 clients sans proposition sont traités à la main.

**Ce que je compte comme une entrée en procédure.** Le BODACC mélange beaucoup de jugements. Je garde l'ouverture d'un redressement ou d'une liquidation, la conversion en liquidation, et la résolution du plan suivie d'une liquidation.

**Exposition nette.** Encours moins la valeur de revente du matériel, avec 30 % de marge de sécurité sur cette valeur. Si le matériel vaut plus que la dette, l'exposition est à zéro.

**Urgent = 15 jours ou moins.** Il faut le temps de réunir les pièces du dossier et de l'envoyer.

**Une watchlist par règles, sans score.** Chaque alerte dit pourquoi le client est là : entreprise cessée, radiation, vente du fonds, changement de dirigeant, comptes non déposés. Un analyste peut la vérifier et la contester.
