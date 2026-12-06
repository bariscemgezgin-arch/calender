from __future__ import annotations

import math
from dataclasses import dataclass

from .models import Signal, SymbolSpec


@dataclass
class RiskParams:
    risk_per_trade_pct: float = 0.5     # % of equity risked at the stop
    max_daily_loss_pct: float = 2.0     # stop opening trades for the day
    max_total_drawdown_pct: float = 8.0 # kill switch: halt bot completely
    max_trades_per_day: int = 3
    max_open_positions: int = 2
    max_spread_atr: float = 0.25        # skip if spread > this * ATR
    min_rr: float = 1.5


class RiskManager:
    def __init__(self, p: RiskParams, start_equity: float):
        self.p = p
        self.peak = start_equity
        self.day = None
        self.day_start_equity = start_equity
        self.trades_today = 0
        self.halted = False
        self.halt_reason = ""

    def on_day(self, day, equity: float):
        if day != self.day:
            self.day = day
            self.day_start_equity = equity
            self.trades_today = 0

    def on_equity(self, equity: float):
        self.peak = max(self.peak, equity)
        dd = (self.peak - equity) / self.peak * 100
        if dd >= self.p.max_total_drawdown_pct and not self.halted:
            self.halted = True
            self.halt_reason = f"total drawdown {dd:.1f}% >= {self.p.max_total_drawdown_pct}%"

    def check(self, sig: Signal, equity: float, spread: float, atr: float, open_positions: int):
        if self.halted:
            return False, f"HALTED: {self.halt_reason}"
        loss_today = (self.day_start_equity - equity) / self.day_start_equity * 100
        if loss_today >= self.p.max_daily_loss_pct:
            return False, f"daily loss {loss_today:.2f}% reached"
        if self.trades_today >= self.p.max_trades_per_day:
            return False, "max trades per day"
        if open_positions >= self.p.max_open_positions:
            return False, "max open positions"
        if atr and spread > self.p.max_spread_atr * atr:
            return False, f"spread {spread:.5f} too wide vs ATR {atr:.5f}"
        rr = abs(sig.tp - sig.entry) / sig.risk if sig.risk else 0
        if rr < self.p.min_rr:
            return False, f"RR {rr:.2f} < {self.p.min_rr}"
        return True, "ok"

    def lots(self, spec: SymbolSpec, sig: Signal, equity: float) -> float:
        """Lot size so that a stop-out loses risk_per_trade_pct of equity (before costs)."""
        risk_money = equity * self.p.risk_per_trade_pct / 100
        loss_per_lot = sig.risk / spec.tick_size * spec.tick_value
        if loss_per_lot <= 0:
            return 0.0
        raw = risk_money / loss_per_lot
        lots = math.floor(raw / spec.vol_step + 1e-9) * spec.vol_step   # always round DOWN
        if lots < spec.vol_min:
            return 0.0     # can't size within risk -> skip, never round up
        return round(min(lots, spec.vol_max), 8)

    def opened(self):
        self.trades_today += 1
