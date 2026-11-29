"""API FastAPI : relie le modèle de détection au tableau de bord.

Lancer en local :  uvicorn app.main:app --reload --port 8000   (depuis le dossier api/)
Documentation interactive : http://localhost:8000/docs
"""
import os
import time
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import Optional

import numpy as np
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from . import report, simulator, storage
from .explain import Explainer
from .model import SEVERITIES, Detector

STATE: dict = {}


def load():
    det = Detector()
    STATE["detector"] = det
    STATE["explainer"] = Explainer(det)


@asynccontextmanager
async def lifespan(_app):
    storage.init_db()
    load()
    yield


app = FastAPI(
    lifespan=lifespan,
    title="Plateforme de détection d'anomalies industrielles",
    description="Score d'anomalie, niveau de gravité et explication SHAP de chaque alerte.",
    version="1.0.0",
)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

# ---------------------------------------------------------------- schémas
class Measure(BaseModel):
    values: dict[str, Optional[float]] = Field(
        ..., description="Valeur de chaque capteur, ex. {'xmeas_1': 0.25, ...}. Un capteur absent ou null est traité comme manquant."
    )
    machine_id: str = "TEP-1"
    timestamp: Optional[str] = Field(None, description="Horodatage de la mesure (fourni par Kafka/Spark)")
    store: bool = True


class Batch(BaseModel):
    measures: list[Measure]


# ---------------------------------------------------------------- logique
def process(measures: list[Measure], explain_all: bool = False) -> list[dict]:
    det: Detector = STATE["detector"]
    exp: Explainer = STATE["explainer"]
    t0 = time.perf_counter()
    X, missing = det.to_matrix([m.values for m in measures])
    scores = det.score(X)
    per_row_ms = (time.perf_counter() - t0) * 1000 / len(measures)

    out = []
    for i, m in enumerate(measures):
        t1 = time.perf_counter()
        sev = det.severity(float(scores[i]))
        is_alert = sev != "normal"
        explanation = exp.explain_row(X[i]) if (is_alert or explain_all) else None
        rec = {
            "ts": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
            "source_ts": m.timestamp,
            "machine_id": m.machine_id,
            "score": float(scores[i]),
            "severity": sev,
            "is_alert": is_alert,
            "main_feature": explanation["top"][0]["feature"] if explanation else None,
            "explanation": explanation,
            "missing": missing[i],
            "detection_ms": round(per_row_ms + (time.perf_counter() - t1) * 1000, 3),
            "model_version": det.bundle.get("version"),
            "values": {f: float(v) for f, v in zip(det.features, X[i])},
        }
        if m.store:
            rec["id"] = storage.save(rec)
        out.append(rec)
    return out


# ---------------------------------------------------------------- routes
@app.get("/health", tags=["système"])
def health():
    det = STATE["detector"]
    return {"status": "ok", "model": det.bundle.get("name"), "version": det.bundle.get("version"),
            "explication": STATE["explainer"].method,
            "rapport_llm": "gemini" if os.getenv("GEMINI_API_KEY") else "local"}


@app.get("/model", tags=["modèle"])
def model_info():
    info = STATE["detector"].info()
    info["explication"] = STATE["explainer"].method
    info["gravites"] = SEVERITIES
    return info


@app.post("/model/reload", tags=["modèle"])
def model_reload():
    """À appeler après avoir remplacé data/model.joblib par un nouveau modèle (Membre 2 / MLflow)."""
    load()
    return model_info()


@app.post("/predict", tags=["détection"])
def predict(m: Measure):
    """Une mesure -> score, gravité et, si alerte, explication."""
    return process([m])[0]


@app.post("/predict/batch", tags=["détection"])
def predict_batch(b: Batch):
    if not b.measures:
        raise HTTPException(400, "Liste vide")
    return process(b.measures)


@app.post("/explain", tags=["détection"])
def explain(m: Measure):
    """Explication SHAP d'une mesure, même si elle n'est pas en alerte (n'est pas enregistrée)."""
    m.store = False
    return process([m], explain_all=True)[0]


@app.get("/alerts", tags=["historique"])
def alerts(limit: int = Query(100, le=5000), severity: Optional[str] = None, machine_id: Optional[str] = None):
    return storage.history(limit, alerts_only=True, severity=severity, machine_id=machine_id, with_values=False)


@app.get("/alerts/{pred_id}", tags=["historique"])
def alert_detail(pred_id: int):
    rec = storage.get(pred_id)
    if not rec:
        raise HTTPException(404, "Introuvable")
    return rec


@app.post("/alerts/{pred_id}/report", tags=["historique"])
def alert_report(pred_id: int, force: bool = False):
    """Rapport en français pour l'opérateur (Gemini si GEMINI_API_KEY est définie, sinon rapport local).
    Le rapport est enregistré : un second appel le renvoie sans rappeler le LLM (sauf force=true)."""
    rec = storage.get(pred_id)
    if not rec:
        raise HTTPException(404, "Introuvable")
    if not rec["is_alert"]:
        raise HTTPException(400, "Cette mesure n'est pas une alerte")
    if rec.get("report") and not force:
        return rec["report"]
    rep = report.generate(rec, STATE["detector"])
    storage.save_report(pred_id, rep)
    return rep


@app.get("/history", tags=["historique"])
def history(limit: int = Query(500, le=10000), machine_id: Optional[str] = None):
    return storage.history(limit, machine_id=machine_id)


@app.get("/stats", tags=["historique"])
def stats():
    return storage.stats()


@app.delete("/history", tags=["historique"])
def clear_history():
    storage.clear()
    return {"status": "historique vidé"}


# ---------------------------------------------------------------- démo
@app.get("/simulate/faults", tags=["démo"])
def simulate_faults():
    return list(simulator.FAULTS)


@app.post("/simulate", tags=["démo"])
def simulate(n: int = Query(1, ge=1, le=500), fault: str = "aucune", intensity: float = 1.0,
             machine_id: str = "TEP-1"):
    """Génère n mesures simulées (avec ou sans panne) et les passe dans le détecteur.
    Sert à la démo tant que le flux Kafka n'est pas branché."""
    if fault not in simulator.FAULTS:
        raise HTTPException(400, f"Panne inconnue. Choix : {list(simulator.FAULTS)}")
    det = STATE["detector"]
    rows = simulator.generate(n, fault, intensity)
    measures = [
        Measure(values={f: float(v) for f, v in zip(det.features, r)}, machine_id=machine_id)
        for r in rows
    ]
    res = process(measures)
    return {"n": n, "fault": fault, "alertes": sum(r["is_alert"] for r in res),
            "gravites": {s: sum(r["severity"] == s for r in res) for s in SEVERITIES}}
