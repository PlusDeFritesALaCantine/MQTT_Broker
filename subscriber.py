"""Subscriber MQTT : écoute les mesures capteur sur EMQX et les persiste en base.

Topic attendu : <pays>/<entrepot>/mesures (ex: bresil/entrepot1/mesures,
equateur/entrepot1/mesures, colombie/entrepot1/mesures). Le wildcard sur les
deux premiers niveaux permet de recevoir les 3 pays sur le même broker/subscriber.
Payload attendu : {"temperature": 29.5, "humidity": 54.2, "timestamp": "..."}

Écrit directement dans la table `measurement` (schéma api_futurekawa), en SQL brut.
Le capteur est retrouvé par son topic (sensor.mqtt_topic) : un topic inconnu est
ignoré et journalisé, il faut d'abord déclarer le capteur en base.
"""

import json
import logging
import os
from datetime import datetime, timezone

import paho.mqtt.client as mqtt
from dotenv import load_dotenv
from sqlalchemy import create_engine, text

load_dotenv()

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)

DB_URL = os.getenv("DB_URL")
MQTT_BROKER = os.getenv("MQTT_BROKER", "localhost")
MQTT_PORT = int(os.getenv("MQTT_PORT", "1883"))
MQTT_TOPIC_MESURES = os.getenv("MQTT_TOPIC_MESURES", "+/+/mesures")

if not DB_URL:
    raise ValueError("DB_URL is not set in environment variables")

engine = create_engine(DB_URL, pool_pre_ping=True)

INSERT_MESURE = text(
    "INSERT INTO measurement (temperature, humidity, timestamp, sensor_id) "
    "SELECT :temperature, :humidity, :timestamp, id FROM sensor WHERE mqtt_topic = :topic"
)


def store_measurement(engine, topic: str, temperature: float, humidity: float, timestamp: str) -> bool:
    """Insère la mesure pour le capteur de ce topic. False si aucun capteur ne correspond."""
    with engine.begin() as conn:
        result = conn.execute(INSERT_MESURE, {
            "topic": topic, "temperature": temperature, "humidity": humidity, "timestamp": timestamp,
        })
    return result.rowcount > 0


def on_connect(client, userdata, flags, rc, properties=None):
    if rc == 0:
        logger.info("Connecté au broker MQTT %s:%s", MQTT_BROKER, MQTT_PORT)
        client.subscribe(MQTT_TOPIC_MESURES, qos=1)
        logger.info("Abonné au topic %s", MQTT_TOPIC_MESURES)
    else:
        logger.error("Échec de connexion au broker, code %s", rc)


def on_message(client, userdata, msg):
    try:
        payload = json.loads(msg.payload.decode("utf-8"))
    except json.JSONDecodeError:
        logger.error("Payload JSON invalide sur %s: %r", msg.topic, msg.payload)
        return

    temperature = payload.get("temperature")
    humidity = payload.get("humidity")
    if temperature is None or humidity is None:
        logger.error("Payload incomplet sur %s: %r", msg.topic, payload)
        return

    timestamp = payload.get("timestamp") or datetime.now(timezone.utc).isoformat()
    try:
        stored = store_measurement(engine, msg.topic, float(temperature), float(humidity), timestamp)
    except Exception:
        logger.exception("Échec de l'insertion en base pour %s", msg.topic)
        return
    if stored:
        logger.info("Mesure insérée [%s] temp=%.1f hum=%.1f", msg.topic, temperature, humidity)
    else:
        logger.error("Aucun capteur déclaré pour le topic %s : mesure ignorée", msg.topic)


def main():
    client = mqtt.Client(callback_api_version=mqtt.CallbackAPIVersion.VERSION2)
    client.on_connect = on_connect
    client.on_message = on_message

    client.connect(MQTT_BROKER, MQTT_PORT, keepalive=60)
    logger.info("Démarrage du subscriber, en attente de messages...")
    client.loop_forever()


if __name__ == "__main__":
    main()
