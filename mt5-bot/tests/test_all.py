import sys, unittest
from datetime import datetime, timedelta
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from ictbot.models import Bar, Signal, SymbolSpec
from ictbot.sessions import server_to_ny, ny_to_server, trading_day, in_window
from ictbot.strategy import IctSilverBullet, StrategyParams
from ictbot.risk import RiskManager, RiskParams
from ictbot.backtest import run_backtest, BtParams
from ictbot.data import synthetic
from ictbot.broker_mt5 import MT5Broker


def scenario():
    """Prev-day high 1.1010 gets swept at 10:05 NY, then MSS + bearish FVG -> short."""
    bars = []
    t = datetime(2024, 1, 2, 9, 0)
    while t < datetime(2024, 1, 2, 17, 0):
        h = 1.1010 if (t.hour, t.minute) == (12, 0) else 1.1002
        bars.append(Bar(t, 1.1000, h, 1.0998, 1.1000)); t += timedelta(minutes=5)
    t = datetime(2024, 1, 2, 17, 0)
    while t < datetime(2024, 1, 3, 10, 5):
        bars.append(Bar(t, 1.1000, 1.1002, 1.0998, 1.1000)); t += timedelta(minutes=5)
    bars += [
        Bar(datetime(2024, 1, 3, 10, 5), 1.1002, 1.1014, 1.1000, 1.1005),   # sweep PDH, closes back below
        Bar(datetime(2024, 1, 3, 10, 10), 1.1005, 1.1006, 1.0990, 1.0996),  # displacement, MSS
        Bar(datetime(2024, 1, 3, 10, 15), 1.0996, 1.0998, 1.0985, 1.0988),  # leaves FVG 1.0998-1.1000
    ]
    return bars


class TestSessions(unittest.TestCase):
    def test_roundtrip(self):
        t = datetime(2024, 7, 10, 10, 0)
        for off in ("ny+7", 3, 0):
            self.assertEqual(server_to_ny(ny_to_server(t, off), off), t)
        self.assertEqual(ny_to_server(t, "ny+7"), datetime(2024, 7, 10, 17, 0))

    def test_trading_day_rolls_at_17(self):
        self.assertEqual(trading_day(datetime(2024, 1, 2, 16, 55)), datetime(2024, 1, 2).date())
        self.assertEqual(trading_day(datetime(2024, 1, 2, 17, 0)), datetime(2024, 1, 3).date())

    def test_window_wrap(self):
        self.assertTrue(in_window(datetime(2024, 1, 1, 23, 0), "20:00", "00:00"))
        self.assertFalse(in_window(datetime(2024, 1, 1, 0, 0), "20:00", "00:00"))


class TestStrategy(unittest.TestCase):
    def test_short_setup(self):
        s = IctSilverBullet("EURUSD")
        sigs = [x for x in (s.on_bar(b) for b in scenario()) if x]
        self.assertEqual(len(sigs), 1)
        g = sigs[0]
        self.assertEqual(g.side, "short")
        self.assertAlmostEqual(g.entry, 1.0999, 6)
        self.assertGreater(g.sl, 1.1014)
        self.assertAlmostEqual(abs(g.tp - g.entry), 2 * g.risk, 8)
        self.assertEqual(g.created, datetime(2024, 1, 3, 10, 15))

    def test_no_lookahead(self):
        """Signals from a truncated series equal the prefix of signals from the full series."""
        data = synthetic(40, seed=3)
        full = []; s = IctSilverBullet("X")
        for b in data:
            x = s.on_bar(b)
            if x: full.append(x)
        cut = data[: len(data) // 2]
        part = []; s = IctSilverBullet("X")
        for b in cut:
            x = s.on_bar(b)
            if x: part.append(x)
        self.assertEqual(part, full[: len(part)])

    def test_one_trade_per_window(self):
        s = IctSilverBullet("EURUSD")
        sigs = [x for x in (s.on_bar(b) for b in scenario() + scenario()[-3:]) if x]
        self.assertEqual(len(sigs), 1)


class TestRisk(unittest.TestCase):
    spec = SymbolSpec("EURUSD", 0.00001, 1.0)
    sig = Signal("EURUSD", "short", 1.1000, 1.1010, 1.0980, datetime(2024, 1, 3, 10, 0),
                 datetime(2024, 1, 3, 10, 30), "ny_am_sb")

    def test_lots_round_down_and_risk_respected(self):
        r = RiskManager(RiskParams(risk_per_trade_pct=0.5), 10_000)
        lots = r.lots(self.spec, self.sig, 10_000)      # risk $50, 100 pips => $10/pip-lot => 0.5 lot
        self.assertAlmostEqual(lots, 0.5)
        loss = self.sig.risk / self.spec.tick_size * self.spec.tick_value * lots
        self.assertLessEqual(loss, 50 + 1e-9)

    def test_too_small_to_size_is_skipped_not_rounded_up(self):
        r = RiskManager(RiskParams(risk_per_trade_pct=0.01), 1_000)
        self.assertEqual(r.lots(self.spec, self.sig, 1_000), 0.0)

    def test_daily_loss_and_kill_switch(self):
        r = RiskManager(RiskParams(max_daily_loss_pct=2, max_total_drawdown_pct=5), 10_000)
        r.on_day(1, 10_000)
        self.assertTrue(r.check(self.sig, 10_000, 0.0001, 0.001, 0)[0])
        self.assertFalse(r.check(self.sig, 9_790, 0.0001, 0.001, 0)[0])   # -2.1% today
        r.on_equity(9_400)
        self.assertTrue(r.halted)
        self.assertFalse(r.check(self.sig, 10_000, 0.0001, 0.001, 0)[0])

    def test_wide_spread_blocked(self):
        r = RiskManager(RiskParams(max_spread_atr=0.25), 10_000); r.on_day(1, 10_000)
        self.assertFalse(r.check(self.sig, 10_000, 0.0005, 0.001, 0)[0])


class TestBacktest(unittest.TestCase):
    def _run(self, bars, tp_bar):
        spec = SymbolSpec("EURUSD", 0.00001, 1.0, spread=0.0)
        data = {"EURUSD": bars + tp_bar}
        return run_backtest(data, {"EURUSD": spec}, StrategyParams(), RiskParams(max_total_drawdown_pct=99),
                            BtParams(commission_per_lot=0, slippage_spread_mult=0))

    def test_target_hit(self):
        tr, _, _ = self._run(scenario(), [
            Bar(datetime(2024, 1, 3, 10, 20), 1.0988, 1.1000, 1.0985, 1.0999),   # retraces to entry 1.0999
            Bar(datetime(2024, 1, 3, 10, 25), 1.0999, 1.0999, 1.0950, 1.0955)])  # runs to target
        self.assertEqual(len(tr), 1)
        self.assertEqual(tr[0].exit_reason, "tp")
        self.assertAlmostEqual(tr[0].r, 2.0, 3)

    def test_same_bar_touch_of_stop_and_target_counts_as_loss(self):
        tr, _, _ = self._run(scenario(), [
            Bar(datetime(2024, 1, 3, 10, 20), 1.0988, 1.1020, 1.0900, 1.1000)])  # fills, hits SL and TP in one bar
        self.assertEqual(tr[0].exit_reason, "sl")
        self.assertAlmostEqual(tr[0].r, -1.0, 3)

    def test_pending_expires(self):
        tr, _, sk = self._run(scenario(), [Bar(datetime(2024, 1, 3, 10, 20 + 5 * i), 1.0988, 1.0990, 1.0980, 1.0985)
                                           for i in range(0, 8)])
        self.assertEqual(tr, [])


class FakeMT5:
    TRADE_ACTION_PENDING, TRADE_ACTION_REMOVE, TRADE_ACTION_DEAL = 5, 8, 1
    ORDER_TYPE_BUY_LIMIT, ORDER_TYPE_SELL_LIMIT = 2, 3
    ORDER_TIME_SPECIFIED, ORDER_FILLING_RETURN = 2, 2
    TRADE_RETCODE_DONE = 10009
    def __init__(self, ok=True): self.sent = []; self.ok = ok
    def order_send(self, req):
        self.sent.append(req)
        class R: pass
        r = R(); r.retcode = 10009 if self.ok else 10013; r.comment = "x"; return r


class TestBroker(unittest.TestCase):
    sig = Signal("EURUSD", "short", 1.09990, 1.10146, 1.09678, datetime(2024, 1, 3, 10, 15),
                 datetime(2024, 1, 3, 10, 50), "ny_am_sb")
    spec = SymbolSpec("EURUSD", 0.00001, 1.0, digits=5)

    def test_request_shape(self):
        m = FakeMT5(); b = MT5Broker("ny+7", 123, {"EURUSD": "EURUSDm"}, mt5=m)
        b.place_limit(self.sig, 0.3, self.spec)
        r = m.sent[0]
        self.assertEqual((r["symbol"], r["type"], r["volume"], r["magic"]), ("EURUSDm", 3, 0.3, 123))
        self.assertTrue(r["sl"] > r["price"] > r["tp"])      # short: SL above, TP below

    def test_rejection_raises(self):
        b = MT5Broker("ny+7", 1, mt5=FakeMT5(ok=False))
        with self.assertRaises(Exception):
            b.place_limit(self.sig, 0.1, self.spec)


if __name__ == "__main__":
    unittest.main()
