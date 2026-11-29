"""Configuration de la plateforme, modifiable par variables d'environnement (Docker)."""
import os
from pathlib import Path

DATA_DIR = Path(os.getenv("DATA_DIR", Path(__file__).resolve().parents[1] / "data"))
DATA_DIR.mkdir(parents=True, exist_ok=True)

# Le modèle du Membre 2 doit être déposé ici (voir README, section "Brancher votre modèle")
MODEL_PATH = Path(os.getenv("MODEL_PATH", DATA_DIR / "model.joblib"))
DB_PATH = Path(os.getenv("DB_PATH", DATA_DIR / "plateforme.db"))

# Nombre de capteurs affichés dans l'explication d'une alerte
TOP_K = int(os.getenv("TOP_K", "5"))
