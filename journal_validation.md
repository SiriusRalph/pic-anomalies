# Journal de validation

| N° | Objectif | Version testée | Résultat observé | Écart et correction |
|---|---|---|---|---|
| J1 | Charger les données normales | pyreadr, FaultFree_Training | 250 000 lignes × 55 colonnes | Aucun écart |
| J2 | Charger le fichier de pannes | pyreadr, Faulty_Testing | Erreur mémoire (3,79 Gio) | Échantillon de 76 800 lignes extrait avec R |
| J3 | Entraîner et évaluer le premier modèle | Isolation Forest, 200 arbres | AUC 0,993 (0,982 à 0,999 selon la panne) | Évaluation partielle : ajouter seuil, F1, fausses alertes |
| J4 | Expliquer une alerte (panne 1) | SHAP TreeExplainer | 8 capteurs classés, cohérents avec la panne | Signe inversé pour que positif = anomalie |
| J5 | Générer le message en français | API Gemini | Erreur 404, modèle retiré | Passage au modèle indiqué par le service |
| J6 | Suivre les essais | MLflow | Module introuvable dans le notebook | Installation dans le bon environnement ; 3 essais enregistrés |
| J7 | Choisir le seuil d'alerte | 99ᵉ percentile, runs normaux 101 à 200 | Seuil = 0,5054 | Aucun écart |
| J8 | Vérifier les fausses alertes | FaultFree_Testing, 50 runs | 1,11 % (objectif ≈ 1 %) | +0,11 %, acceptable |
| J9 | Tester sur des pannes simulées à un seul capteur | Isolation Forest + seuil | Rappel 2 % (F1 0,039) | Le modèle rate les pannes locales : ajout d'un second modèle |
| J10 | Second modèle | PCA (31 composantes, 90 % de variance), seuil 99ᵉ percentile = 11,47 | F1 0,761 ; capteur figé détecté à 1,6 % | Valeur figée = valeur normale : ajout d'une règle |
| J11 | Détecter un capteur figé | Règle : écart-type nul sur 10 lignes (30 min) | Capteur figé détecté à 99,1 % | Système final F1 0,965, fausses alertes 1,12 % |
| J12 | Supervision temps réel | Streamlit, rejeu du run 21 avec injection de pannes | Alerte, explication et délai de détection affichés ; ≈ 7 ms de calcul par ligne | Aucun écart |
