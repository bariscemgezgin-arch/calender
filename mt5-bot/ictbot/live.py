from __future__ import annotations

import json
import logging
import os
import time
from datetime import datetime
from pathlib import Path

from .broker_mt5 import MT5Broker
from .risk import RiskManager
from .sessions import minute_of_day, parse_hm, trading_day
from .strategy import IctSilverBullet

log = logging.getLogger("ictbot")


class LiveRunner:
    def __init__(self, cfg: dict, broker: MT5Broker, state_path="state.json"):
        self.cfg = cfg
        self.b = broker
        self.mode = cfg["general"]["mode"]
        self.state_path = Path(state_path)
        self.symbols = cfg["general"]["symbols"]
        self.strat = {s: IctSilverBullet(s, cfg["strategy"]) for s in self.symbols}
        self.last_bar = {}
        self.specs = {}
        self.flat_m = parse_hm(cfg["backtest"].flat_time)
        self.risk: RiskManager | None = None

    # ---- safety gate ----
    def _guard(self):
        kind = self.b.account_kind()
        if self.mode == "demo" and kind != "demo":
            raise SystemExit(f"mode=demo ama hesap '{kind}'. Durduruldu.")
        if self.mode == "live":
            if kind != "live":
                raise SystemExit("mode=live ama hesap demo görünüyor.")
            if os.environ.get("ICTBOT_CONFIRM_LIVE") != "YES":
                raise SystemExit("Gerçek hesap için ortam değişkeni ICTBOT_CONFIRM_LIVE=YES gerekir.")
        log.info("mode=%s hesap=%s equity=%.2f", self.mode, kind, self.b.equity())

    # ---- persistence (restart-safe daily limits) ----
    def _load(self, equity):
        self.risk = RiskManager(self.cfg["risk"], equity)
        if self.state_path.exists():
            s = json.loads(self.state_path.read_text())
            self.risk.peak = s["peak"]
            self.risk.halted = s["halted"]
            self.risk.halt_reason = s.get("halt_reason", "")
            if s["day"] == str(trading_day(self.now_ny())):
                self.risk.day = trading_day(self.now_ny())
                self.risk.day_start_equity = s["day_start_equity"]
                self.risk.trades_today = s["trades_today"]

    def _save(self):
        r = self.risk
        self.state_path.write_text(json.dumps(dict(
            day=str(r.day), day_start_equity=r.day_start_equity, trades_today=r.trades_today,
            peak=r.peak, halted=r.halted, halt_reason=r.halt_reason)))

    def now_ny(self) -> datetime:
        bars = [b for b in self.last_bar.values()]
        return max(bars) if bars else datetime.now()

    # ---- main ----
    def start(self):
        self._guard()
        eq = self.b.equity()
        for s in self.symbols:
            self.specs[s] = self.b.spec(s)
            for bar in self.b.closed_bars(s, self.cfg["general"]["warmup_bars"]):
                self.strat[s].on_bar(bar)       # warm-up; signals discarded on purpose
                self.last_bar[s] = bar.t
        self._load(eq)
        log.info("hazır: %s", ", ".join(self.symbols))

    def step(self):
        eq = self.b.equity()
        self.risk.on_equity(eq)
        for s in self.symbols:
            new = [x for x in self.b.closed_bars(s, 3) if x.t > self.last_bar[s]]
            for bar in new:
                self.last_bar[s] = bar.t
                self.risk.on_day(trading_day(bar.t), eq)
                self._flat_check(bar.t)
                sig = self.strat[s].on_bar(bar)
                if sig:
                    self._handle_signal(sig, eq)
        self._save()

    def _flat_check(self, t: datetime):
        if minute_of_day(t) >= self.flat_m or self.risk.halted:
            for o in self.b.pendings():
                self._act("cancel", lambda o=o: self.b.cancel_pending(o))
            for p in self.b.positions():
                self._act("close", lambda p=p: self.b.close_position(p))

    def _handle_signal(self, sig, eq):
        spec = self.specs[sig.symbol]
        spec = self.b.spec(sig.symbol)         # fresh spread
        n_open = len(self.b.positions()) + len(self.b.pendings())
        ok, why = self.risk.check(sig, eq, spec.spread, self.strat[sig.symbol].atr or 0, n_open)
        lots = self.risk.lots(spec, sig, eq) if ok else 0
        log.info("SİNYAL %s %s entry=%.5f sl=%.5f tp=%.5f lots=%s risk=%s (%s)",
                 sig.symbol, sig.side, sig.entry, sig.sl, sig.tp, lots, why, sig.reason)
        if not ok or lots <= 0:
            return
        if self.mode == "dry_run":
            log.info("dry_run: emir gönderilmedi")
            self.risk.opened()
            return
        self._act("place", lambda: self.b.place_limit(sig, lots, spec))
        self.risk.opened()

    def _act(self, what, fn):
        if self.mode == "dry_run":
            log.info("dry_run %s", what)
            return
        try:
            fn()
        except Exception:
            log.exception("%s başarısız", what)

    def run(self):
        self.start()
        while True:
            try:
                self.step()
            except Exception:
                log.exception("döngü hatası (devam ediliyor)")
            time.sleep(self.cfg["general"]["poll_seconds"])
