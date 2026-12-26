"""The team's shared status rule: what each segment is like at any speed.

available < SSD(v) -> ssd_deficit, else available < OSD(v) -> no_overtaking, else overtake_ok.
Advisory speed = the highest speed whose SSD fits within the available distance.
CONTRACT.md has the full wording; engine/classify.py applies the same rule.
"""
import json
from dataclasses import dataclass, replace

import numpy as np
import pandas as pd

from routes import REPO

SIGN_STEP_KMPH = 5      # advisory speeds are rounded down to a multiple of this
TABLE_PATH = REPO / "engine" / "irc_table.json"

# Copy of engine/irc_table.json, used only if that file is missing. Update both together.
BACKUP = {
    "rows": [
        {"speed_kmph": 40, "ssd_m": 45, "osd_m": 165},
        {"speed_kmph": 50, "ssd_m": 60, "osd_m": 235},
        {"speed_kmph": 60, "ssd_m": 80, "osd_m": 300},
        {"speed_kmph": 80, "ssd_m": 130, "osd_m": 470},
        {"speed_kmph": 100, "ssd_m": 180, "osd_m": 640},
    ],
    "source": "IRC:73-2023, Table 5.2 (p. 25) and Table 5.3 (p. 29)",
    "values_verified": True,
}


@dataclass(frozen=True)
class SpeedTable:
    speeds: tuple
    ssd: tuple
    osd: tuple
    source: str
    verified: bool
    problem: str = ""       # why the backup is in use, if it is

    def ssd_at(self, speed):
        return float(np.interp(speed, self.speeds, self.ssd))

    def stop_at(self, speed):
        """Like ssd_at, but below the first row it runs straight down to 0 m at 0 km/h, as advisory() does."""
        return float(np.interp(speed, (0, *self.speeds), (0, *self.ssd)))

    def osd_at(self, speed):
        return float(np.interp(speed, self.speeds, self.osd))

    def advisory(self, available_m):
        """Rounded down to a sign speed. Below the first row, SSD runs straight down to 0 m at 0 km/h."""
        speed = np.interp(available_m, (0, *self.ssd), (0, *self.speeds))
        return np.maximum(np.floor(speed / SIGN_STEP_KMPH + 1e-9) * SIGN_STEP_KMPH, SIGN_STEP_KMPH)


def parse_table(data):
    rows = sorted(data["rows"], key=lambda r: r["speed_kmph"])
    columns = [tuple(float(r[k]) for r in rows) for k in ("speed_kmph", "ssd_m", "osd_m")]
    if len(rows) < 2 or any(b <= a for c in columns for a, b in zip(c, c[1:])):
        raise ValueError("needs two or more rows, with distances that grow with speed")
    return SpeedTable(*columns, str(data.get("source", "")), data.get("values_verified") is True)


def load_table(path=TABLE_PATH):
    fallback = parse_table(BACKUP)
    if not path.exists():
        return replace(fallback, problem="engine/irc_table.json is missing")
    try:
        return parse_table(json.loads(path.read_text(encoding="utf-8")))
    except (ValueError, KeyError, TypeError, AttributeError) as err:
        return replace(fallback, problem=f"engine/irc_table.json could not be read ({err!r})")


def at_speed(route, speed, table):
    """A copy of the route with status, required distances and advisory worked out at this speed."""
    df = route.segments.copy()
    see, ssd, osd = df["available_sd_m"], table.ssd_at(speed), table.osd_at(speed)
    status = np.select([see < ssd, see < osd], ["ssd_deficit", "no_overtaking"], "overtake_ok")
    df["status"] = df["status"].where(see.isna(), status)     # no distance given: keep the engine's word
    df["required_ssd_m"], df["required_osd_m"] = ssd, osd
    df["advisory_speed_kmph"] = table.advisory(see)
    df["advisory_text"] = [advisory_text(a, table, needed) for a, needed in zip(df["advisory_speed_kmph"], see < ssd)]
    return replace(route, segments=df)


def advisory_text(advisory, table, needed):
    if pd.isna(advisory):
        return "Not given"
    text = f"{advisory:.0f}{'+' if advisory >= table.speeds[-1] else ''} km/h"
    return text if needed else f"{text} (not needed)"
