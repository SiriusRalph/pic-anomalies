# Détection intelligente des anomalies de production

Projet PIC 3pH · 5ᵉ année Big Data & IA · HESTIM

Équipe : Fatima Ezzahra BOUGSISSA · Nada MAHROUZ · Sara BOURAS · Mehdi SALLEK

## Le problème

Quand un capteur se trompe ou qu'une panne commence sans que personne ne la voie, les conséquences peuvent être graves.
En 2005, à la raffinerie BP de Texas City, un indicateur de niveau défaillant et une alarme muette ont précédé une explosion qui a tué 15 personnes.
La même année, à Buncefield (Royaume-Uni), une jauge de niveau bloquée a conduit au débordement d'un réservoir et à l'explosion du dépôt.

Notre système surveille **tous les capteurs en même temps**, détecte le comportement anormal **avant** la panne et **explique** à l'opérateur où regarder.
Il s'agit d'une couche de surveillance supplémentaire, pas d'un remplacement des systèmes de sécurité.

## Les données

Procédé chimique simulé **Tennessee Eastman** (52 capteurs, une mesure toutes les 3 minutes), version de Rieth et al. publiée sur Harvard Dataverse.
Les fichiers de données sont trop lourds pour GitHub : ils ne sont pas dans le dépôt (voir « Lancer le projet »).

## Ce qui fonctionne

| Étape | Contenu | Fichier |
|---|---|---|
| Modèle 1 | Isolation Forest, explicabilité SHAP, message opérateur (LLM), suivi MLflow | `notebooks/01_isolation_forest_shap_mlflow.ipynb` |
| Seuil d'alerte | 99ᵉ percentile des scores sur des données normales jamais vues | `notebooks/02_seuil_pannes_pca.ipynb` |
| Pannes simulées | Saut, dérive lente, capteur figé, pics aberrants | `notebooks/02_seuil_pannes_pca.ipynb` |
| Modèle 2 | PCA (erreur de reconstruction) + règle « capteur figé » | `notebooks/02_seuil_pannes_pca.ipynb` |
| Supervision | Tableau de bord temps réel avec injection de pannes et explication | `dashboard/dashboard.py` |

## Résultats

**Modèle 1 (Isolation Forest) sur les pannes réelles du jeu TEP** : AUC 0,993 (pannes 1, 2, 6 et 13 : de 0,982 à 0,999).

**Sur nos pannes simulées, qui ne touchent qu'un seul capteur** (pourcentage de lignes en panne détectées) :

| Panne | Isolation Forest | PCA | Système final (PCA + règle) |
|---|---|---|---|
| Saut de température | 2,4 % | 98,7 % | 98,7 % |
| Dérive lente de pression | 2,9 % | 83,2 % | 83,2 % |
| Capteur figé | 0,6 % | 1,6 % | 99,1 % |
| Pics aberrants | 4,9 % | 100 % | 100 % |

| Modèle | Précision | Rappel | F1 | Fausses alertes |
|---|---|---|---|---|
| Isolation Forest | 0,68 | 0,02 | 0,039 | 1,66 % |
| PCA | 0,99 | 0,618 | 0,761 | 1,12 % |
| **Système final** | **0,993** | **0,938** | **0,965** | **1,12 %** |

**Ce que nous avons appris** : l'Isolation Forest repère très bien les pannes qui touchent beaucoup de capteurs, mais rate celles qui ne touchent qu'un seul capteur.
La PCA apprend les relations entre capteurs et repère un capteur qui « sort du rang ».
Un capteur figé garde une valeur normale : aucun modèle ne le voit, d'où la règle simple « aucune variation pendant 30 minutes ».

## Lancer le projet

1. Télécharger `TEP_FaultFree_Training.RData` et `TEP_FaultFree_Testing.RData` depuis Harvard Dataverse (Rieth et al.) dans `C:\pic\tep\`.
2. Installer les dépendances : `py -m pip install -r requirements.txt`
3. Exécuter `notebooks/02_seuil_pannes_pca.ipynb` jusqu'à la sauvegarde du modèle (`modele_final.joblib`, `demo_run.csv`).
4. Lancer le tableau de bord : `py -m streamlit run dashboard/dashboard.py`
   (dossier des données modifiable avec la variable d'environnement `PIC_DOSSIER`).

## Prochaines étapes

- Flux temps réel : rejeu des données dans **Kafka**, traitement par **Spark Structured Streaming**, stockage historisé.
- Modèle adapté aux séries temporelles : **autoencodeur LSTM**, comparé aux deux modèles actuels dans MLflow.
- Déploiement reproductible avec **Docker Compose**.
- Tests automatisés et cas limites supplémentaires (flux interrompu, données manquantes).

## Journal de validation

Voir [`journal_validation.md`](journal_validation.md).
