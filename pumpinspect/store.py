"""PostgreSQL access for equipment cards, measurements, and observation history."""

from datetime import datetime, timezone
import json
import math
import time

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from . import demo_trends, recommendations
from .paths import VAR

METRICS = {
    "temperature_c": ("Температура датчика", "°C"),
    "vibration_mm_s": ("Виброскорость", "мм/с"),
    "pressure_out_bar": ("Давление на выходе", "бар"),
    "current_a": ("Ток", "А"),
    "operating_hours": ("Наработка", "ч"),
}
SCENARIOS = dict(zip(demo_trends.TAGS, (
    "Штатный режим", "Перегрев и коррозия", "Пониженное давление", "Вибрация и повышенный ток",
)))


def now():
    return datetime.now(timezone.utc).isoformat()


class Store:
    def __init__(self):
        self.settings = json.loads((VAR / "config.json").read_text(encoding="utf-8"))

    def connect(self):
        return psycopg.connect(self.settings["database"], row_factory=dict_row, connect_timeout=5)

    def equipment(self):
        with self.connect() as conn:
            return conn.execute("SELECT tag, name, serial_no FROM equipment ORDER BY tag").fetchall()

    def passport(self, tag):
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM v_equipment_passport WHERE tag=%s", (tag,)).fetchone()
            if not row:
                return None
            eid = row["equipment_id"]
            row["limits"] = conn.execute(
                "SELECT l.*, d.filename FROM equipment_limits l LEFT JOIN documents d ON d.id=l.source_document_id "
                "WHERE equipment_id=%s AND status='approved'", (eid,)
            ).fetchall()
            row["documents"] = conn.execute(
                "SELECT d.id,d.filename,d.mime_type FROM equipment_documents ed JOIN documents d ON d.id=ed.document_id "
                "WHERE equipment_id=%s ORDER BY d.id", (eid,)
            ).fetchall()
            row["maintenance"] = conn.execute(
                "SELECT * FROM v_maintenance_due WHERE tag=%s AND status='approved'", (tag,)
            ).fetchall()
            return row

    def telemetry(self, tag, demo):
        passport = self.passport(tag)
        if not passport:
            return None
        if demo:
            point = demo_trends.latest(tag)
            if not point:
                return None
            measured = dict(zip(demo_trends.KEYS, point["vals"]))
            measured["measured_at"] = datetime.fromtimestamp(point["tick"], timezone.utc).isoformat()
            measured["operating_hours"] = round(1200 + (point["tick"] - self.settings["demo_epoch"]) / 3600, 2)
            spectrum = {key: point[key] for key in ("time", "rpm", "rms", "x1", "x2", "hf")}
            source = "Симулятор"
            with self.connect() as conn:
                passport["limits"] = conn.execute(
                    "SELECT * FROM equipment_limits WHERE equipment_id=%s AND status='demo'",
                    (passport["equipment_id"],),
                ).fetchall()
        else:
            with self.connect() as conn:
                measured = conn.execute(
                    "SELECT measurement FROM v_equipment_latest_measurement WHERE tag=%s", (tag,)
                ).fetchone()["measurement"]
            spectrum = (measured.get("vibration_spectrum") or {}) if measured else {}
            source = measured.get("data_origin", "unknown") if measured else "Нет измерений в БД"
        timestamp = measured.get("measured_at") if measured else None
        stale = not timestamp or (datetime.now(timezone.utc) - datetime.fromisoformat(timestamp)).total_seconds() > 30
        cells = metric_cells(measured or {}, passport["limits"], stale)
        if stale:
            spectrum = {}
        return {
            "alerts": recommendations.evaluate(spectrum, cells),
            "spectrum": spectrum,
            "spectrum_source": "Демоспектр" if demo else "Датчики",
            "tag": tag, "demo": demo, "scenario": SCENARIOS.get(tag) if demo else None,
            "source": source, "measured_at": timestamp, "server_at": now(), "stale": stale, "metrics": cells,
        }

    def save_measurement(self, value):
        stamp = datetime.fromisoformat(value["measured_at"].replace("Z", "+00:00"))
        if stamp.tzinfo is None or stamp.timestamp() > time.time() + 60:
            raise ValueError("Укажите фактическую дату измерения с часовым поясом.")
        values = [value.get(key) for key in METRICS]
        if any(num is not None and (type(num) not in (int, float) or not math.isfinite(num)) for num in values):
            raise ValueError("Некорректное значение метрики.")
        spectrum = value.get("vibration_spectrum", {})
        if not isinstance(spectrum, dict) or any(
            key not in ("x1", "x2", "hf") or type(num) not in (int, float) or not math.isfinite(num) or num < 0
            for key, num in spectrum.items()
        ):
            raise ValueError("Некорректный спектр вибрации.")
        if not spectrum and all(num is None for num in values):
            raise ValueError("Измерения отсутствуют.")
        with self.connect() as conn:
            return conn.execute(
                "INSERT INTO measurements(equipment_id,measured_at,temperature_c,vibration_mm_s,pressure_out_bar,"
                "current_a,operating_hours,data_origin,vibration_spectrum) "
                "SELECT id,%s,%s,%s,%s,%s,%s,%s,%s FROM equipment WHERE tag=%s RETURNING id",
                (stamp, *values, "sensor_api", Jsonb(spectrum), value["tag"]),
            ).fetchone()

    def history(self, tag):
        with self.connect() as conn:
            return conn.execute(
                "SELECT i.id,i.created_at,i.frame_id,i.observations FROM inspections i "
                "JOIN equipment e ON e.id=i.equipment_id WHERE e.tag=%s ORDER BY i.created_at DESC LIMIT 12",
                (tag,),
            ).fetchall()

    def document(self, id_):
        with self.connect() as conn:
            return conn.execute("SELECT content,mime_type FROM documents WHERE id=%s", (id_,)).fetchone()

    def save_analysis(self, job):
        with self.connect() as conn:
            conn.execute(
                "INSERT INTO inspections(equipment_id,frame_id,observations,decision,notes) "
                "SELECT id,%s,%s,'pending',%s FROM equipment WHERE tag=%s",
                (job["id"], Jsonb(job), "Автоматическая гипотеза. Требуется осмотр.", job["tag"]),
            )


def metric_cells(measured, rules, stale):
    limits = {rule["metric"]: rule for rule in rules}
    out = []
    for key, (label, unit) in METRICS.items():
        value = measured.get(key)
        limit = limits.get(key)
        if value is None:
            state = "no_data"
        elif stale:
            state = "stale"
        elif not limit:
            state = "no_limit"
        else:
            low, high = limit["lower_bound"], limit["upper_bound"]
            outside = (low is not None and value < float(low)) or (high is not None and value > float(high))
            state = "outside" if outside else "within"
        out.append(dict(metric=key, label=label, unit=unit, value=value, state=state, limit=limit))
    return out
