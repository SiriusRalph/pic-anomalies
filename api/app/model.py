"""Chargement du modèle de détection et calcul du score d'anomalie.

CONTRAT AVEC LE MEMBRE 2 (modèles IA)
-------------------------------------
Le modèle est un fichier joblib contenant un dictionnaire :

    {
        "model": objet entraîné,              # IsolationForest, ou wrapper du LSTM Autoencoder
        "scaler": StandardScaler ou None,     # même normalisation qu'à l'entraînement
        "features": [...52 noms...],          # ordre des colonnes
        "thresholds": {"faible": t1, "moyenne": t2, "critique": t3},  # sur le score d'anomalie
        "fill_values": [...],                 # valeur de remplacement si un capteur manque
        "name": "IsolationForest", "version": "v1",
    }

Score d'anomalie : plus il est grand, plus c'est anormal.
 - si l'objet a une méthode anomaly_score(X) -> on l'utilise (cas LSTM Autoencoder)
 - sinon on prend -model.score_samples(X) (cas scikit-learn, ex. Isolation Forest)

Tant que le Membre 2 n'a pas livré son modèle, un Isolation Forest de démonstration
est entraîné automatiquement sur des données simulées.
"""
from datetime import datetime, timezone

import joblib
import numpy as np
from sklearn.ensemble import IsolationForest
from sklearn.preprocessing import StandardScaler

from . import simulator
from .config import MODEL_PATH
from .features import FEATURES

SEVERITIES = ["normal", "faible", "moyenne", "critique"]


def train_demo_model(path=MODEL_PATH) -> dict:
    """Entraîne un Isolation Forest sur le fonctionnement normal simulé."""
    X_train = simulator.generate(5000, "aucune", seed=1)
    X_val = simulator.generate(5000, "aucune", seed=2)

    scaler = StandardScaler().fit(X_train)
    model = IsolationForest(n_estimators=200, contamination="auto", random_state=0)
    model.fit(scaler.transform(X_train))

    val_scores = -model.score_samples(scaler.transform(X_val))
    p99, p999 = np.percentile(val_scores, [99, 99.9])
    thresholds = {
        "faible": float(p99),
        "moyenne": float(p999),
        "critique": float(p999 + 2 * (p999 - p99)),
    }
    bundle = {
        "model": model,
        "scaler": scaler,
        "features": FEATURES,
        "thresholds": thresholds,
        "fill_values": X_train.mean(axis=0).tolist(),
        "name": "IsolationForest (démo, données simulées)",
        "version": "demo-0.1",
        "trained_at": datetime.now(timezone.utc).isoformat(),
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(bundle, path)
    return bundle


class Detector:
    def __init__(self, path=MODEL_PATH):
        self.path = path
        self.bundle = joblib.load(path) if path.exists() else train_demo_model(path)
        self.model = self.bundle["model"]
        self.scaler = self.bundle.get("scaler")
        self.features = list(self.bundle["features"])
        self.thresholds = self.bundle["thresholds"]
        self.fill_values = np.asarray(
            self.bundle.get("fill_values") or np.zeros(len(self.features)), dtype=float
        )

    # ---- préparation -------------------------------------------------
    def to_matrix(self, rows: list[dict]) -> tuple[np.ndarray, list[list[str]]]:
        """Dictionnaires -> matrice ordonnée. Les capteurs manquants sont remplacés
        par leur valeur habituelle et signalés (capteur en panne / donnée perdue)."""
        X = np.empty((len(rows), len(self.features)))
        missing = []
        for i, row in enumerate(rows):
            miss = []
            for j, f in enumerate(self.features):
                v = row.get(f)
                if v is None or (isinstance(v, float) and np.isnan(v)):
                    X[i, j] = self.fill_values[j]
                    miss.append(f)
                else:
                    X[i, j] = float(v)
            missing.append(miss)
        return X, missing

    def transform(self, X: np.ndarray) -> np.ndarray:
        return self.scaler.transform(X) if self.scaler is not None else X

    # ---- score et gravité --------------------------------------------
    def score(self, X: np.ndarray) -> np.ndarray:
        Xs = self.transform(X)
        if hasattr(self.model, "anomaly_score"):
            return np.asarray(self.model.anomaly_score(Xs), dtype=float)
        return -self.model.score_samples(Xs)

    def severity(self, score: float) -> str:
        t = self.thresholds
        if score >= t["critique"]:
            return "critique"
        if score >= t["moyenne"]:
            return "moyenne"
        if score >= t["faible"]:
            return "faible"
        return "normal"

    def info(self) -> dict:
        return {
            "name": self.bundle.get("name", type(self.model).__name__),
            "version": self.bundle.get("version", "inconnue"),
            "trained_at": self.bundle.get("trained_at"),
            "n_features": len(self.features),
            "features": self.features,
            "thresholds": self.thresholds,
            "path": str(self.path),
        }
