from sqlalchemy import create_engine, text

from subscriber import store_measurement


def _engine():
    engine = create_engine("sqlite://")
    with engine.begin() as conn:
        conn.execute(text("CREATE TABLE sensor (id INTEGER PRIMARY KEY, mqtt_topic TEXT)"))
        conn.execute(text("CREATE TABLE measurement (id INTEGER PRIMARY KEY, temperature REAL, "
                          "humidity REAL, timestamp TEXT, sensor_id INTEGER)"))
        conn.execute(text("INSERT INTO sensor VALUES (1, 'bresil/entrepot1/mesures')"))
    return engine


def test_measurement_is_stored_for_the_sensor_of_the_topic():
    engine = _engine()
    assert store_measurement(engine, "bresil/entrepot1/mesures", 29.5, 54.2, "2026-12-08T10:00:00Z")
    with engine.connect() as conn:
        assert conn.execute(text("SELECT sensor_id, temperature, humidity FROM measurement")).all() == [(1, 29.5, 54.2)]


def test_unknown_topic_is_not_stored():
    engine = _engine()
    assert store_measurement(engine, "france/entrepot1/mesures", 20.0, 50.0, "2026-12-08T10:00:00Z") is False
    with engine.connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM measurement")).scalar() == 0
