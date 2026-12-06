"""Time handling. Everything inside the bot runs on New York wall-clock time,
because ICT windows (killzones, Silver Bullet) are defined in NY time."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

NY = ZoneInfo("America/New_York")


def server_to_ny(server_naive: datetime, offset) -> datetime:
    """Convert MT5 server time (naive) to NY naive time.

    offset: "ny+7"  -> server clock is always NY + 7h (most MT5 brokers: GMT+2 winter / GMT+3 summer)
            number  -> fixed hours ahead of UTC (e.g. 0 for Exness, 3 for a fixed GMT+3 broker)
    """
    if isinstance(offset, str):
        if offset.lower().replace(" ", "") != "ny+7":
            raise ValueError(f"unknown server offset {offset!r}")
        return server_naive - timedelta(hours=7)
    utc = server_naive.replace(tzinfo=timezone.utc) - timedelta(hours=float(offset))
    return utc.astimezone(NY).replace(tzinfo=None)


def ny_to_server(ny_naive: datetime, offset) -> datetime:
    if isinstance(offset, str):
        return ny_naive + timedelta(hours=7)
    utc = ny_naive.replace(tzinfo=NY).astimezone(timezone.utc)
    return (utc + timedelta(hours=float(offset))).replace(tzinfo=None)


def trading_day(t: datetime) -> datetime.date:
    """FX day rolls at 17:00 NY."""
    return (t + timedelta(hours=7)).date()


def parse_hm(s: str) -> int:
    h, m = s.split(":")
    return int(h) * 60 + int(m)


def minute_of_day(t: datetime) -> int:
    return t.hour * 60 + t.minute


def in_window(t: datetime, start: str, end: str) -> bool:
    m = minute_of_day(t)
    a, b = parse_hm(start), parse_hm(end)
    return a <= m < b if a <= b else (m >= a or m < b)
