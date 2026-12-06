from __future__ import annotations

import csv
import math
import random
from datetime import datetime, timedelta

from .models import Bar
from .sessions import server_to_ny


def load_csv(path: str, server_offset) -> list[Bar]:
    """CSV exported by export_history.py (or MT5 'Export bars'): time,open,high,low,close,tick_volume."""
    bars: list[Bar] = []
    with open(path, newline="") as f:
        sample = f.read(2048)
        f.seek(0)
        delim = "\t" if sample.count("\t") > sample.count(",") else ","
        for row in csv.DictReader(f, delimiter=delim):
            row = {k.strip("<>").lower(): v for k, v in row.items()}
            ts = row["time"] if "time" in row else row["date"] + " " + row["time"]
            ts = ts.replace(".", "-", 2).replace("T", " ")
            fmt = "%Y-%m-%d %H:%M:%S" if ts.count(":") == 2 else "%Y-%m-%d %H:%M"
            t = server_to_ny(datetime.strptime(ts, fmt), server_offset)
            bars.append(Bar(t, float(row["open"]), float(row["high"]), float(row["low"]),
                            float(row["close"]), float(row.get("tick_volume", row.get("volume", 0)) or 0)))
    bars.sort(key=lambda b: b.t)
    return bars


def synthetic(days: int = 120, start_price: float = 1.10, seed: int = 1,
              daily_vol: float = 0.006, tick: float = 0.00001) -> list[Bar]:
    """Pure random-walk M5 bars, Mon-Fri, NY time, 17:00 -> 17:00 trading day.
    NO edge by construction: a sane bot must NOT make money on it (it should lose ~costs)."""
    rnd = random.Random(seed)
    bars: list[Bar] = []
    price = start_price
    t = datetime(2024, 1, 1, 17, 0)
    per_bar = daily_vol / math.sqrt(288)
    end = t + timedelta(days=days)
    while t < end:
        wd = t.weekday()   # Mon=0
        closed = (wd == 5) or (wd == 4 and t.hour >= 17) or (wd == 6 and t.hour < 17)
        if not closed:
            hour = t.hour + t.minute / 60
            # more volatile during London/NY hours, quiet otherwise
            vm = 1.8 if 2 <= hour < 11 else (1.2 if 11 <= hour < 16 else 0.6)
            o = price
            path = [o]
            for _ in range(4):
                path.append(path[-1] * (1 + rnd.gauss(0, per_bar * vm / 2)))
            c = path[-1]
            h = max(path) * (1 + abs(rnd.gauss(0, per_bar * vm / 6)))
            l = min(path) * (1 - abs(rnd.gauss(0, per_bar * vm / 6)))
            r = lambda x: round(x / tick) * tick
            bars.append(Bar(t, r(o), r(h), r(l), r(c), 100))
            price = c
        t += timedelta(minutes=5)
    return bars
