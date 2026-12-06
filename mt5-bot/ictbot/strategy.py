"""ICT Silver Bullet style model on 5-minute bars.

Sequence inside a killzone window (NY time):
  1. SWEEP  - price runs a liquidity level (prev-day H/L, Asia H/L, London H/L) and closes back inside.
  2. MSS    - a close beyond the most recent opposing swing (market structure shift).
  3. FVG    - the fair value gap left by the displacement; limit entry at a fraction of the gap.
  4. SL beyond the sweep extreme, TP at fixed R multiple. One trade per window per symbol.

The class is incremental (on_bar), so backtest and live run exactly the same code.
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from .models import Bar, Signal
from .sessions import in_window, trading_day, minute_of_day, parse_hm


@dataclass
class StrategyParams:
    windows: dict = field(default_factory=lambda: {
        "london_sb": ("03:00", "04:00"),
        "ny_am_sb": ("10:00", "11:00"),
        "ny_pm_sb": ("14:00", "15:00"),
    })
    asia: tuple = ("20:00", "00:00")
    london: tuple = ("02:00", "05:00")
    atr_period: int = 14
    mss_lookback: int = 6          # bars before the sweep that define the swing to break
    mss_max_bars: int = 12         # sweep goes stale if no MSS within N bars
    min_fvg_atr: float = 0.15
    fvg_entry_frac: float = 0.5    # 0 = proximal edge, 1 = distal edge
    sl_buffer_atr: float = 0.10
    min_stop_atr: float = 0.5
    max_stop_atr: float = 4.0
    rr: float = 2.0
    max_wait_bars: int = 6         # pending order lifetime
    bar_minutes: int = 5


class IctSilverBullet:
    def __init__(self, symbol: str, params: StrategyParams | None = None):
        self.symbol = symbol
        self.p = params or StrategyParams()
        self.bars: deque[Bar] = deque(maxlen=400)
        self._atr: float | None = None
        self._prev_close: float | None = None
        self._day = None
        self._day_hi = self._day_lo = None
        self._pd_hi = self._pd_lo = None
        self._asia_hi = self._asia_lo = None
        self._ldn_hi = self._ldn_lo = None
        self._used: set = set()          # (day, window) already traded
        self._swept: set = set()         # (day, level_name) already swept
        self._sweep = None               # dict describing the active sweep

    # ---------- indicators / levels ----------
    @property
    def atr(self):
        return self._atr

    def _update_atr(self, b: Bar):
        if self._prev_close is None:
            tr = b.h - b.l
        else:
            tr = max(b.h - b.l, abs(b.h - self._prev_close), abs(b.l - self._prev_close))
        n = self.p.atr_period
        self._atr = tr if self._atr is None else (self._atr * (n - 1) + tr) / n
        self._prev_close = b.c

    @staticmethod
    def _ext(cur, v, fn):
        return v if cur is None else fn(cur, v)

    def _update_levels(self, b: Bar):
        day = trading_day(b.t)
        if day != self._day:
            if self._day is not None:
                self._pd_hi, self._pd_lo = self._day_hi, self._day_lo
            self._day = day
            self._day_hi = self._day_lo = None
            self._asia_hi = self._asia_lo = self._ldn_hi = self._ldn_lo = None
            self._sweep = None
        # session ranges only accumulate while the session is open, so they are
        # "final" liquidity once it ends
        if in_window(b.t, *self.p.asia):
            self._asia_hi = self._ext(self._asia_hi, b.h, max)
            self._asia_lo = self._ext(self._asia_lo, b.l, min)
        if in_window(b.t, *self.p.london):
            self._ldn_hi = self._ext(self._ldn_hi, b.h, max)
            self._ldn_lo = self._ext(self._ldn_lo, b.l, min)
        self._day_hi = self._ext(self._day_hi, b.h, max)
        self._day_lo = self._ext(self._day_lo, b.l, min)

    def _levels(self, now: datetime):
        """Liquidity levels that are already formed at `now`. (name, price, kind)"""
        m = minute_of_day(now)
        out = []
        if self._pd_hi is not None:
            out += [("PDH", self._pd_hi, "high"), ("PDL", self._pd_lo, "low")]
        asia_end = parse_hm(self.p.asia[1])
        if self._asia_hi is not None and (m >= asia_end and m < parse_hm("17:00")):
            out += [("ASH", self._asia_hi, "high"), ("ASL", self._asia_lo, "low")]
        if self._ldn_hi is not None and m >= parse_hm(self.p.london[1]):
            out += [("LDH", self._ldn_hi, "high"), ("LDL", self._ldn_lo, "low")]
        return out

    # ---------- main entry ----------
    def on_bar(self, b: Bar) -> Signal | None:
        self.bars.append(b)
        self._update_atr(b)
        sig = None
        if self._atr and len(self.bars) > self.p.mss_lookback + 3:
            sig = self._evaluate(b)
        self._update_levels(b)   # after evaluation: levels must exclude the current bar
        return sig

    def _window_of(self, t: datetime):
        for name, (s, e) in self.p.windows.items():
            if in_window(t, s, e):
                return name
        return None

    def _evaluate(self, b: Bar) -> Signal | None:
        day = trading_day(b.t)
        win = self._window_of(b.t)
        if win is None:
            self._sweep = None
            return None
        if (day, win) in self._used:
            return None

        bars = list(self.bars)
        if self._sweep is None:
            for name, price, kind in self._levels(b.t):
                if (day, name) in self._swept:
                    continue
                if kind == "high" and b.h > price and b.c < price:
                    self._swept.add((day, name))
                    ref = min(x.l for x in bars[-(self.p.mss_lookback + 1):])
                    self._sweep = dict(side="short", extreme=b.h, ref=ref, level=name,
                                       idx=len(bars) - 1, age=0)
                    break
                if kind == "low" and b.l < price and b.c > price:
                    self._swept.add((day, name))
                    ref = max(x.h for x in bars[-(self.p.mss_lookback + 1):])
                    self._sweep = dict(side="long", extreme=b.l, ref=ref, level=name,
                                       idx=len(bars) - 1, age=0)
                    break
            return None

        sw = self._sweep
        sw["age"] += 1
        if sw["age"] > self.p.mss_max_bars:
            self._sweep = None
            return None
        # keep the extreme current while the sweep is still developing
        if sw["side"] == "short":
            sw["extreme"] = max(sw["extreme"], b.h)
            broke = b.c < sw["ref"]
        else:
            sw["extreme"] = min(sw["extreme"], b.l)
            broke = b.c > sw["ref"]
        if not broke:
            return None

        gap = self._latest_fvg(bars, sw)
        atr = self._atr
        if gap is None or (gap[1] - gap[0]) < self.p.min_fvg_atr * atr:
            return None
        lo, hi = gap
        f = self.p.fvg_entry_frac
        if sw["side"] == "short":
            entry = lo + (hi - lo) * f             # short retraces up: proximal edge = gap low
            sl = sw["extreme"] + self.p.sl_buffer_atr * atr
            if entry <= b.c or entry >= sl:
                return None
            risk = sl - entry
            tp = entry - self.p.rr * risk
        else:
            entry = hi - (hi - lo) * f             # long retraces down: proximal edge = gap high
            sl = sw["extreme"] - self.p.sl_buffer_atr * atr
            if entry >= b.c or entry <= sl:
                return None
            risk = entry - sl
            tp = entry + self.p.rr * risk
        if not (self.p.min_stop_atr * atr <= risk <= self.p.max_stop_atr * atr):
            self._sweep = None
            return None

        self._used.add((day, win))
        self._sweep = None
        return Signal(
            symbol=self.symbol, side=sw["side"], entry=entry, sl=sl, tp=tp,
            created=b.t, expires=b.t + timedelta(minutes=self.p.bar_minutes * (self.p.max_wait_bars + 1)),
            window=win, reason=f"sweep {sw['level']} -> MSS -> FVG",
        )

    def _latest_fvg(self, bars: list[Bar], sw) -> tuple[float, float] | None:
        """Most recent FVG in the displacement leg: (low, high) of the gap.
        Short -> bearish gap: bars[i-2].l > bars[i].h ; Long -> bullish: bars[i-2].h < bars[i].l"""
        start = max(sw["idx"] - 1, 2)
        for i in range(len(bars) - 1, start, -1):
            a, c = bars[i - 2], bars[i]
            if sw["side"] == "short" and a.l > c.h:
                return (c.h, a.l)
            if sw["side"] == "long" and a.h < c.l:
                return (a.h, c.l)
        return None
