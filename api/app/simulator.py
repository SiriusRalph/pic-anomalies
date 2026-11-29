"""Simulateur de capteurs "façon Tennessee Eastman", pour faire tourner la plateforme
en démo tant que le flux Kafka du Membre 1 n'est pas branché.

Chaque variable oscille autour d'une valeur stable (fonctionnement normal).
Une panne fait dériver quelques variables précises, ce qui permet de vérifier
que l'explication SHAP retrouve bien les bons capteurs.
"""
import numpy as np

from .features import FEATURES

_rng_params = np.random.default_rng(42)
MEANS = _rng_params.uniform(10, 100, len(FEATURES))
STDS = MEANS * _rng_params.uniform(0.005, 0.02, len(FEATURES))

# Pannes de démonstration : variables touchées et amplitude (en nombre d'écarts-types)
FAULTS = {
    "aucune": {},
    "temperature_reacteur": {"xmeas_9": 12.0, "xmeas_21": 8.0, "xmv_10": -6.0},
    "pression_reacteur": {"xmeas_7": 12.0, "xmeas_13": 7.0, "xmeas_16": 6.0},
    "alimentation_A": {"xmeas_1": -13.0, "xmv_3": 8.0, "xmeas_6": -5.0},
    "compresseur": {"xmeas_20": 12.0, "xmv_5": -8.0, "xmeas_5": 6.0},
}

_IDX = {f: i for i, f in enumerate(FEATURES)}

# Dans un vrai procédé chimique, une panne se propage : d'autres variables
# bougent un peu (effet secondaire). On ajoute 15 variables secondaires par panne,
# avec un décalage plus faible que les variables principales.
_PROPAGATION = {}
for _k, (_name, _main) in enumerate(FAULTS.items()):
    if not _main:
        continue
    _r = np.random.default_rng(100 + _k)
    _others = [f for f in FEATURES if f not in _main]
    _chosen = _r.choice(_others, 15, replace=False)
    _PROPAGATION[_name] = {f: float(_r.choice([-1, 1]) * _r.uniform(2, 3)) for f in _chosen}


def generate(n: int = 1, fault: str = "aucune", intensity: float = 1.0, seed=None) -> np.ndarray:
    """Retourne un tableau (n, 52) de mesures simulées."""
    rng = np.random.default_rng(seed)
    x = MEANS + rng.normal(0, 1, (n, len(FEATURES))) * STDS
    shifts = {**_PROPAGATION.get(fault, {}), **FAULTS.get(fault, {})}
    for feat, shift in shifts.items():
        j = _IDX[feat]
        x[:, j] += shift * intensity * STDS[j]
    return x


def generate_dict(fault: str = "aucune", intensity: float = 1.0) -> dict:
    row = generate(1, fault, intensity)[0]
    return {f: float(v) for f, v in zip(FEATURES, row)}
