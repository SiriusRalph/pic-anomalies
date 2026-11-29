"""Pont Kafka -> API : lit les mesures (nettoyées par Spark) et les envoie au détecteur.

C'est le point de rencontre avec le Membre 1. Format attendu d'un message Kafka (JSON) :

    {"timestamp": "2026-10-21T10:00:00Z", "machine_id": "TEP-1",
     "xmeas_1": 0.25, ..., "xmv_11": 18.4}

(ou bien {"timestamp": ..., "machine_id": ..., "values": {...}}). Un capteur absent ou null
est accepté : l'API le remplace et le signale comme manquant.

Variables d'environnement : KAFKA_BOOTSTRAP (kafka:9092), KAFKA_TOPIC (capteurs_propres),
API_URL (http://api:8000), BATCH_SIZE (20).
"""
import json
import os
import time

import requests
from kafka import KafkaConsumer

BOOTSTRAP = os.getenv("KAFKA_BOOTSTRAP", "kafka:9092")
TOPIC = os.getenv("KAFKA_TOPIC", "capteurs_propres")
API_URL = os.getenv("API_URL", "http://api:8000")
BATCH_SIZE = int(os.getenv("BATCH_SIZE", "20"))


def to_measure(msg: dict) -> dict:
    values = msg.get("values") or {k: v for k, v in msg.items() if k.startswith(("xmeas_", "xmv_"))}
    return {"values": values, "machine_id": msg.get("machine_id", "TEP-1"), "timestamp": msg.get("timestamp")}


def main():
    while True:
        try:
            consumer = KafkaConsumer(
                TOPIC, bootstrap_servers=BOOTSTRAP, group_id="plateforme-detection",
                value_deserializer=lambda b: json.loads(b.decode("utf-8")), auto_offset_reset="latest",
            )
            break
        except Exception as e:  # Kafka pas encore prêt au démarrage de Docker Compose
            print(f"Kafka indisponible ({e}), nouvel essai dans 5 s")
            time.sleep(5)

    print(f"Écoute du topic {TOPIC} sur {BOOTSTRAP} -> {API_URL}")
    while True:
        polled = consumer.poll(timeout_ms=1000, max_records=BATCH_SIZE)
        batch = [to_measure(r.value) for recs in polled.values() for r in recs]
        if not batch:
            continue
        try:
            res = requests.post(f"{API_URL}/predict/batch", json={"measures": batch}, timeout=30).json()
            n_alerts = sum(r["is_alert"] for r in res)
            print(f"{len(batch)} mesures traitées, {n_alerts} alertes")
        except requests.RequestException as e:
            print(f"API injoignable : {e}")


if __name__ == "__main__":
    main()
