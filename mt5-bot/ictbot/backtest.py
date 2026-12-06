from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime

from .models import Bar, Signal, SymbolSpec, Trade
from .risk import RiskManager, RiskParams
from .sessions import minute_of_day, parse_hm, trading_day
from .strategy import IctSilverBullet, StrategyParams


@dataclass
class BtParams:
    start_equity: float = 10_000.0
    flat_time: str = "15:55"        # NY: close everything (pure day trading, no overnight)
    slippage_spread_mult: float = 0.5   # extra adverse slippage = mult * spread, each trade
    commission_per_lot: float = 6.0     # account currency, round turn


def run_backtest(data: dict[str, list[Bar]], specs: dict[str, SymbolSpec],
                 sp: StrategyParams, rp: RiskParams, bp: BtParams):
    strat = {s: IctSilverBullet(s, sp) for s in data}
    risk = RiskManager(rp, bp.start_equity)
    equity = bp.start_equity
    curve: list[tuple[datetime, float]] = []
    pending: dict[str, tuple[Signal, float]] = {}
    open_pos: dict[str, Trade] = {}
    closed: list[Trade] = []
    skipped = defaultdict(int)
    flat_m = parse_hm(bp.flat_time)

    by_t: dict[datetime, dict[str, Bar]] = defaultdict(dict)
    for s, bars in data.items():
        for b in bars:
            by_t[b.t][s] = b

    def close(tr: Trade, t, price, why):
        nonlocal equity
        spec = specs[tr.symbol]
        d = 1 if tr.side == "long" else -1
        cost = spec.spread * (1 + bp.slippage_spread_mult)
        move = d * (price - tr.entry) - cost
        money = move / spec.tick_size * spec.tick_value * tr.lots - bp.commission_per_lot * tr.lots
        risk_dist = abs(tr.entry - tr.sl)
        tr.exit_time, tr.exit, tr.exit_reason = t, price, why
        tr.pnl, tr.r = money, move / risk_dist
        equity += money
        closed.append(tr)
        del open_pos[tr.symbol]
        risk.on_equity(equity)

    for t in sorted(by_t):
        risk.on_day(trading_day(t), equity)
        for s, b in by_t[t].items():
            spec = specs[s]
            # 1) pending order: expire or fill
            if s in pending:
                sig, lots = pending[s]
                if b.t >= sig.expires or minute_of_day(b.t) >= flat_m:
                    del pending[s]
                    skipped["expired"] += 1
                else:
                    touched = b.h >= sig.entry if sig.side == "short" else b.l <= sig.entry
                    if touched:
                        del pending[s]
                        open_pos[s] = Trade(s, sig.side, sig.window, b.t, sig.entry, sig.sl, sig.tp, lots,
                                            meta={"reason": sig.reason})
                        risk.opened()
                        # same-bar exit check below uses this bar too (conservative)
            # 2) open position: stop first, then target, then time exit
            if s in open_pos:
                tr = open_pos[s]
                if tr.side == "long":
                    hit_sl, hit_tp = b.l <= tr.sl, b.h >= tr.tp
                else:
                    hit_sl, hit_tp = b.h >= tr.sl, b.l <= tr.tp
                if hit_sl:
                    close(tr, b.t, tr.sl, "sl")
                elif hit_tp:
                    close(tr, b.t, tr.tp, "tp")
                elif minute_of_day(b.t) >= flat_m:
                    close(tr, b.t, b.o, "flat")
            # 3) strategy
            sig = strat[s].on_bar(b)
            if sig and s not in pending and s not in open_pos:
                ok, why = risk.check(sig, equity, spec.spread, strat[s].atr or 0, len(open_pos))
                lots = risk.lots(spec, sig, equity) if ok else 0
                if ok and lots > 0:
                    pending[s] = (sig, lots)
                else:
                    skipped[why if not ok else "lot<min"] += 1
        curve.append((t, equity))
    return closed, curve, dict(skipped)


def metrics(trades: list[Trade], curve, start_equity: float) -> dict:
    n = len(trades)
    if n == 0:
        return {"trades": 0}
    wins = [t for t in trades if t.pnl > 0]
    gp = sum(t.pnl for t in wins)
    gl = -sum(t.pnl for t in trades if t.pnl <= 0)
    peak, mdd = start_equity, 0.0
    for _, e in curve:
        peak = max(peak, e)
        mdd = max(mdd, (peak - e) / peak * 100)
    rs = [t.r for t in trades]
    mean_r = sum(rs) / n
    sd = math.sqrt(sum((x - mean_r) ** 2 for x in rs) / max(n - 1, 1))
    return {
        "trades": n,
        "win_rate_%": round(len(wins) / n * 100, 1),
        "avg_R": round(mean_r, 3),
        "profit_factor": round(gp / gl, 2) if gl else float("inf"),
        "net_pnl": round(sum(t.pnl for t in trades), 2),
        "return_%": round((curve[-1][1] / start_equity - 1) * 100, 2),
        "max_drawdown_%": round(mdd, 2),
        "t_stat_R": round(mean_r / (sd / math.sqrt(n)), 2) if sd else 0.0,
    }


def split_oos(trades, curve, start_equity, frac=0.7):
    """In-sample / out-of-sample split by time. Tune ONLY on the first part."""
    if not curve:
        return {}, {}
    cut = curve[int(len(curve) * frac)][0]
    a = [t for t in trades if t.exit_time <= cut]
    b = [t for t in trades if t.exit_time > cut]
    ca = [x for x in curve if x[0] <= cut]
    cb = [x for x in curve if x[0] > cut]
    return metrics(a, ca, start_equity), metrics(b, cb, ca[-1][1] if ca else start_equity)
