"""Tests de l'API (lancer depuis la racine : pytest -q)."""
import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("DATA_DIR", tempfile.mkdtemp())
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "api"))

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app import simulator  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        c.delete("/history")
        yield c


def test_health(client):
    r = client.get("/health").json()
    assert r["status"] == "ok"
    assert r["explication"] == "shap"


def test_mesure_normale_pas_d_alerte(client):
    r = client.post("/simulate", params={"n": 200, "fault": "aucune"}).json()
    assert r["alertes"] <= 10  # au plus ~5 % de fausses alertes


def test_panne_detectee_et_expliquee(client):
    values = simulator.generate_dict("pression_reacteur", intensity=1.0)
    r = client.post("/predict", json={"values": values}).json()
    assert r["is_alert"]
    assert r["severity"] in ("faible", "moyenne", "critique")
    top = [t["feature"] for t in r["explanation"]["top"]]
    assert "xmeas_7" in top  # le capteur de pression doit ressortir
    assert "Pression du réacteur" in r["explanation"]["text"]


def test_capteur_manquant(client):
    values = simulator.generate_dict()
    values["xmeas_9"] = None
    r = client.post("/predict", json={"values": values}).json()
    assert r["missing"] == ["xmeas_9"]


def test_historique_et_stats(client):
    s = client.get("/stats").json()
    assert s["total"] >= 202
    alerts = client.get("/alerts").json()
    assert all(a["is_alert"] for a in alerts)
    detail = client.get(f"/alerts/{alerts[-1]['id']}").json()
    assert len(detail["values"]) == 52


def test_temps_de_detection(client):
    r = client.post("/predict", json={"values": simulator.generate_dict("compresseur")}).json()
    assert r["detection_ms"] < 500


def test_rapport_operateur(client, monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    values = simulator.generate_dict("compresseur", intensity=1.0)
    r = client.post("/predict", json={"values": values}).json()
    rep = client.post(f"/alerts/{r['id']}/report").json()
    assert rep["source"] == "local"
    assert "Action recommandée" in rep["text"]
    assert "écarts-types" in rep["resume"]
    assert client.get(f"/alerts/{r['id']}").json()["report"]["text"] == rep["text"]
