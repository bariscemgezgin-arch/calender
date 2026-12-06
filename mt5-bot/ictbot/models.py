from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime


@dataclass(frozen=True)
class Bar:
    """One closed candle. `t` is the open time in New York wall-clock (naive)."""
    t: datetime
    o: float
    h: float
    l: float
    c: float
    v: float = 0.0


@dataclass(frozen=True)
class Signal:
    symbol: str
    side: str            # "long" | "short"
    entry: float         # limit price
    sl: float
    tp: float
    created: datetime    # NY time of the bar that produced it
    expires: datetime    # pending order is cancelled after this NY time
    window: str
    reason: str = ""

    @property
    def risk(self) -> float:
        return abs(self.entry - self.sl)


@dataclass(frozen=True)
class SymbolSpec:
    """Contract maths. Money per lot for a price move = move / tick_size * tick_value."""
    name: str
    tick_size: float
    tick_value: float            # account currency per tick per 1 lot
    vol_min: float = 0.01
    vol_max: float = 100.0
    vol_step: float = 0.01
    spread: float = 0.0          # typical spread in price units (backtest cost)
    digits: int = 5


@dataclass
class Trade:
    symbol: str
    side: str
    window: str
    entry_time: datetime
    entry: float
    sl: float
    tp: float
    lots: float
    exit_time: datetime | None = None
    exit: float | None = None
    exit_reason: str = ""
    pnl: float = 0.0
    r: float = 0.0
    meta: dict = field(default_factory=dict)
