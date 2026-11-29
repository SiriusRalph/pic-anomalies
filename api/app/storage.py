"""Historique des prédictions et des alertes (SQLite).

SQLite suffit pour la démo et ne demande aucun serveur. Si l'équipe choisit
PostgreSQL / TimescaleDB, seules les fonctions de ce fichier sont à adapter.
"""
import json
import sqlite3
from contextlib import contextmanager

from .config import DB_PATH

SCHEMA = """
CREATE TABLE IF NOT EXISTS predictions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT NOT NULL,
    machine_id TEXT NOT NULL,
    score REAL NOT NULL,
    severity TEXT NOT NULL,
    is_alert INTEGER NOT NULL,
    main_feature TEXT,
    explanation TEXT,
    missing TEXT,
    detection_ms REAL,
    model_version TEXT,
    source_ts TEXT,
    values_json TEXT NOT NULL,
    report TEXT
);
CREATE INDEX IF NOT EXISTS idx_pred_alert ON predictions(is_alert, id);
"""


@contextmanager
def connect():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db():
    with connect() as c:
        c.executescript(SCHEMA)
        cols = [r[1] for r in c.execute("PRAGMA table_info(predictions)")]
        if "report" not in cols:  # base créée par une version précédente
            c.execute("ALTER TABLE predictions ADD COLUMN report TEXT")


def save_report(pred_id: int, report: dict):
    with connect() as c:
        c.execute("UPDATE predictions SET report = ? WHERE id = ?",
                  (json.dumps(report, ensure_ascii=False), pred_id))


def save(rec: dict) -> int:
    with connect() as c:
        cur = c.execute(
            """INSERT INTO predictions (ts, machine_id, score, severity, is_alert, main_feature,
               explanation, missing, detection_ms, model_version, source_ts, values_json)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                rec["ts"], rec["machine_id"], rec["score"], rec["severity"], int(rec["is_alert"]),
                rec.get("main_feature"), json.dumps(rec.get("explanation"), ensure_ascii=False),
                json.dumps(rec.get("missing", [])), rec.get("detection_ms"),
                rec.get("model_version"), rec.get("source_ts"), json.dumps(rec["values"]),
            ),
        )
        return cur.lastrowid


def _row(r: sqlite3.Row, with_values: bool) -> dict:
    d = dict(r)
    d["is_alert"] = bool(d["is_alert"])
    d["explanation"] = json.loads(d["explanation"]) if d["explanation"] else None
    d["missing"] = json.loads(d["missing"]) if d["missing"] else []
    d["report"] = json.loads(d["report"]) if d.get("report") else None
    v = d.pop("values_json")
    if with_values:
        d["values"] = json.loads(v)
    return d


def history(limit=500, alerts_only=False, severity=None, machine_id=None, with_values=True):
    q = "SELECT * FROM predictions WHERE 1=1"
    args = []
    if alerts_only:
        q += " AND is_alert = 1"
    if severity:
        q += " AND severity = ?"
        args.append(severity)
    if machine_id:
        q += " AND machine_id = ?"
        args.append(machine_id)
    q += " ORDER BY id DESC LIMIT ?"
    args.append(limit)
    with connect() as c:
        rows = c.execute(q, args).fetchall()
    return [_row(r, with_values) for r in reversed(rows)]


def get(pred_id: int):
    with connect() as c:
        r = c.execute("SELECT * FROM predictions WHERE id = ?", (pred_id,)).fetchone()
    return _row(r, True) if r else None


def stats() -> dict:
    with connect() as c:
        total = c.execute("SELECT COUNT(*) FROM predictions").fetchone()[0]
        by_sev = dict(c.execute("SELECT severity, COUNT(*) FROM predictions GROUP BY severity").fetchall())
        avg_ms = c.execute("SELECT AVG(detection_ms) FROM predictions").fetchone()[0]
        top = c.execute(
            """SELECT main_feature, COUNT(*) n FROM predictions WHERE is_alert = 1
               GROUP BY main_feature ORDER BY n DESC LIMIT 5"""
        ).fetchall()
    alerts = total - by_sev.get("normal", 0)
    return {
        "total": total,
        "alertes": alerts,
        "taux_alerte": alerts / total if total else 0.0,
        "par_gravite": {s: by_sev.get(s, 0) for s in ["normal", "faible", "moyenne", "critique"]},
        "temps_detection_moyen_ms": avg_ms,
        "capteurs_les_plus_en_cause": [{"feature": r[0], "alertes": r[1]} for r in top],
    }


def clear():
    with connect() as c:
        c.execute("DELETE FROM predictions")
