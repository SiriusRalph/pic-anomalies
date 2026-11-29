# Plateforme de détection d'anomalies : API + tableau de bord

Partie **Membre 3 : Explication et tableau de bord**. Cette plateforme reçoit les mesures des capteurs,
calcule un score d'anomalie avec le modèle, classe l'alerte par gravité, **explique chaque alerte avec SHAP**
(« l'alerte vient surtout de la pression du réacteur ») et affiche tout dans un tableau de bord Streamlit.

```
Kafka (Membre 1) ──► bridge ──► API FastAPI ──► SQLite (historique)
                                  │  ├─ modèle (Membre 2) : score d'anomalie
                                  │  └─ SHAP : capteurs responsables
                                  ▼
                        Dashboard Streamlit (graphiques, alertes, gravité, historique)
```

Elle fonctionne **dès maintenant, seule**, grâce à un mode démo (capteurs simulés + Isolation Forest
de démonstration). Quand les autres parties arrivent, on les branche sans réécrire la plateforme.

## Arborescence

```
plateforme/
├── api/
│   ├── app/
│   │   ├── main.py        routes de l'API
│   │   ├── model.py       chargement du modèle, score, niveaux de gravité
│   │   ├── explain.py     explication SHAP + phrase en français
│   │   ├── report.py      rapport opérateur généré par Gemini (LLM)
│   │   ├── storage.py     historique (SQLite)
│   │   ├── simulator.py   capteurs simulés pour la démo
│   │   ├── features.py    les 52 variables TEP et leurs noms en français
│   │   └── config.py      chemins et réglages
│   ├── requirements.txt
│   └── Dockerfile
├── dashboard/   app.py (Streamlit), requirements.txt, Dockerfile
├── bridge/      kafka_to_api.py : lit Kafka et envoie à l'API
├── tests/       test_api.py
└── docker-compose.yml
```

## Lancer la plateforme

### Avec Docker (recommandé)

```bash
docker compose up --build
```

- Tableau de bord : http://localhost:8501
- API et documentation interactive : http://localhost:8000/docs

Avec Kafka et le pont Kafka → API : `docker compose --profile kafka up --build`.

### Sans Docker (pour développer)

```bash
# Terminal 1 : API
cd api
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000

# Terminal 2 : tableau de bord
cd dashboard
pip install -r requirements.txt
streamlit run app.py
```

Au premier lancement, s'il n'y a pas de `data/model.joblib`, l'API entraîne un Isolation Forest de
démonstration (quelques secondes).

### Faire une démo

Dans la barre latérale du tableau de bord : choisir une situation (ex. « Pression réacteur »),
l'intensité, puis **Envoyer les mesures**. Ou activer **Démo continue** pour un flux en direct.

### Tests

```bash
pip install pytest httpx
pytest -q
```

Les tests vérifient : peu de fausses alertes en fonctionnement normal, détection d'une panne,
explication qui retrouve le bon capteur, gestion d'un capteur manquant, historique et temps de détection.

## Rapport automatique par LLM (Gemini)

Sur chaque alerte, le bouton **Générer le rapport (IA)** de l'onglet Alertes envoie à Gemini un résumé
de l'explication SHAP (capteurs en cause, écart à la normale en écarts-types). Gemini renvoie un message
court : ce qui se passe, les capteurs à surveiller, une action recommandée, toujours formulée comme
« cause probable ». Le rapport est enregistré avec l'alerte.

**La clé API ne doit jamais apparaître dans le code ni dans un notebook.** Elle est lue dans la variable
d'environnement `GEMINI_API_KEY` :

```powershell
# Sans Docker (PowerShell), avant de lancer l'API
$env:GEMINI_API_KEY = "votre-clé"
```

Avec Docker : copier `.env.example` en `.env` et y mettre la clé (`.env` est ignoré par Git).

Sans clé, ou si Gemini ne répond pas, l'API produit un rapport local à partir de l'explication SHAP :
la démo fonctionne donc toujours, même sans internet.

## Le tableau de bord

| Onglet | Contenu |
|---|---|
| **Temps réel** | Indicateurs (mesures, alertes, taux d'alerte, état actuel, temps de détection), courbe du score avec les 3 seuils, courbes des capteurs choisis, dernières alertes expliquées |
| **Alertes** | Tableau filtrable par gravité ; détail d'une alerte : graphique SHAP, valeur mesurée contre valeur habituelle, sens (hausse ou baisse), capteurs manquants |
| **Historique** | Répartition par gravité, capteurs les plus souvent en cause, export CSV |
| **Modèle** | Nom, version, seuils, bouton pour recharger le modèle |

**Niveaux de gravité** : 🟢 normal, 🟡 faible, 🟠 moyenne, 🔴 critique, selon la position du score
par rapport à trois seuils.

## Les routes de l'API

| Méthode | Route | Rôle |
|---|---|---|
| GET | `/health` | État de l'API et du modèle |
| GET | `/model` | Infos du modèle (version, seuils, variables) |
| POST | `/model/reload` | Recharge `model.joblib` après une mise à jour |
| POST | `/predict` | Une mesure → score, gravité, explication si alerte |
| POST | `/predict/batch` | Plusieurs mesures d'un coup (utilisé par le pont Kafka) |
| POST | `/alerts/{id}/report` | Rapport en français pour l'opérateur (Gemini, ou rapport local sans clé) |
| POST | `/explain` | Explication SHAP d'une mesure, même normale (non enregistrée) |
| GET | `/alerts`, `/alerts/{id}` | Liste et détail des alertes |
| GET | `/history`, `/stats` | Historique complet et statistiques |
| DELETE | `/history` | Vider l'historique |
| POST | `/simulate` | Mode démo : génère n mesures avec ou sans panne |

Exemple de réponse de `/predict` pour une alerte :

```json
{
  "score": 0.526, "severity": "critique", "is_alert": true,
  "main_feature": "xmeas_7", "detection_ms": 4.6, "missing": [],
  "explanation": {
    "method": "shap",
    "text": "L'alerte vient surtout de « Pression du réacteur » (xmeas_7, 12% de l'anomalie, hausse anormale), puis de ...",
    "top": [{"feature": "xmeas_7", "label": "Pression du réacteur", "part": 0.12,
             "value": 81.2, "valeur_habituelle": 74.9, "sens": "hausse"}]
  }
}
```

## Brancher le travail des autres membres

### Membre 1 : flux Kafka

Publier sur le topic `capteurs_propres` un message JSON par mesure :

```json
{"timestamp": "2026-10-21T10:00:00Z", "machine_id": "TEP-1", "xmeas_1": 0.25, "...": 0, "xmv_11": 18.4}
```

Les 52 colonnes s'appellent `xmeas_1` à `xmeas_41` et `xmv_1` à `xmv_11`. Un capteur absent ou `null`
est accepté : l'API le remplace par sa valeur habituelle et le signale comme manquant.
Le pont (`bridge/`) lit ce topic et appelle `/predict/batch`.

### Membre 2 : modèle

Déposer un fichier `data/model.joblib`, puis cliquer sur **Recharger le modèle** (ou `POST /model/reload`).
Format attendu :

```python
import joblib, numpy as np
from sklearn.ensemble import IsolationForest
from sklearn.preprocessing import StandardScaler

scaler = StandardScaler().fit(X_normal)                 # X_normal : données normales TEP, 52 colonnes
model = IsolationForest(n_estimators=200, random_state=0).fit(scaler.transform(X_normal))

scores_val = -model.score_samples(scaler.transform(X_val_normal))  # plus grand = plus anormal
t1, t2 = np.percentile(scores_val, [99, 99.9])

joblib.dump({
    "model": model,
    "scaler": scaler,
    "features": [f"xmeas_{i}" for i in range(1, 42)] + [f"xmv_{i}" for i in range(1, 12)],
    "thresholds": {"faible": t1, "moyenne": t2, "critique": t2 + 2 * (t2 - t1)},  # seuils choisis par le Membre 2
    "fill_values": X_normal.mean(axis=0).tolist(),
    "name": "IsolationForest", "version": "v1",
}, "data/model.joblib")
```

Pour le **LSTM Autoencoder**, mettre dans `"model"` un petit objet Python qui a une méthode
`anomaly_score(X)` (erreur de reconstruction par ligne) et, si possible, `explain(X)`
(erreur de reconstruction par capteur, qui sert d'explication). Sans `explain`, l'API utilise l'écart
de chaque capteur à sa valeur habituelle. SHAP par arbres ne s'applique qu'à l'Isolation Forest.

### Membre 4 : Docker, MLflow, tests

- Les services `api` et `dashboard` de `docker-compose.yml` peuvent être copiés dans le compose global.
- MLflow : exporter le modèle choisi en `model.joblib` dans le volume `data/`, puis appeler `/model/reload`.
- Le temps de détection de chaque mesure est enregistré (`detection_ms`) et visible dans `/stats`.

## Points à savoir expliquer au jury

- **Pourquoi SHAP ?** Il répartit le score d'une alerte entre les capteurs. Pour l'Isolation Forest,
  SHAP mesure combien chaque capteur raccourcit le chemin d'isolement dans les arbres ; un capteur qui
  isole vite la mesure la rend anormale.
- **Les seuils** sont fixés sur des données *normales* de validation : 99e percentile = faible,
  99,9e = moyenne, au-delà = critique. Donc environ 1 % de fausses alertes attendues en normal.
- **Résultats sur les vraies données TEP** : l'Isolation Forest entraîné sur 100 simulations normales
  obtient une AUC de 0,993 sur les pannes 1, 2, 6 et 13, car les vraies pannes se propagent à de
  nombreux capteurs. Sur les données simulées du mode démo, une panne qui ne touche que 2 ou 3 capteurs
  sur 52 fait moins monter le score : c'est une limite du simulateur, pas du modèle réel.
- **Pourquoi un LLM après SHAP ?** SHAP dit *quels* capteurs sont en cause ; le LLM le traduit en
  message utile pour l'opérateur. Le LLM ne décide pas de l'alerte : il ne fait que la rédiger.
- **Capteur en panne** : une valeur absente est remplacée et signalée, l'alerte reste calculable.
- **Mode démo** : les données simulées ne sont pas le dataset TEP. Elles servent à tester la chaîne.
  Les vrais résultats viennent du modèle du Membre 2 entraîné sur TEP.
