"""Reproducible telemetry for the four training scenarios."""

import math
import time
from datetime import datetime, timezone

KEYS = ("temperature_c", "vibration_mm_s", "pressure_out_bar", "current_a")
BASE = ((53, 2.1, 6.5, 18), (88, 2.8, 6.4, 19), (62, 3.1, 1.4, 22), (68, 8.2, 6.3, 29))
TAGS = tuple(f"AMS-PS-{number:03d}" for number in range(1, 5))
SPECTRA = ((1.1, .6, .7), (4.8, .8, .9), (1.1, 2.9, 1.1), (2.1, 1.4, 4.1))


def sample(tag, tick):
    profile = TAGS.index(tag)
    values = [
        round(value + amplitude * math.sin(tick / period), 2)
        for value, amplitude, period in zip(BASE[profile], (1.5, .25, .2, .4), (15, 11, 19, 8))
    ]
    x1, x2, hf = (round(value + .12 * math.sin(tick / 17), 2) for value in SPECTRA[profile])
    return {
        "tick": tick, "vals": values, "rms": values[1], "x1": x1, "x2": x2, "hf": hf,
        "rpm": 1480, "time": datetime.fromtimestamp(tick, timezone.utc).isoformat(),
    }


def latest(tag):
    return sample(tag, int(time.time()) // 5 * 5) if tag in TAGS else None


def history(db, tag, demo):
    if demo:
        if tag not in TAGS:
            return []
        end = int(time.time()) // 5 * 5
        return [sample(tag, tick) for tick in range(end - 600, end + 1, 5)]
    with db() as conn:
        return conn.execute(
            """SELECT extract(epoch FROM m.measured_at)::float8 AS tick,
                      ARRAY[m.temperature_c,m.vibration_mm_s,m.pressure_out_bar,m.current_a] AS vals
               FROM measurements m JOIN equipment e ON e.id=m.equipment_id
               WHERE e.tag=%s AND m.measured_at >= now()-interval '10 minutes' AND m.data_origin='sensor_api'
               ORDER BY m.measured_at""",
            (tag,),
        ).fetchall()
