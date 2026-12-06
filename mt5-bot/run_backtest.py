"""Kullanım:
  python run_backtest.py --synthetic                       # rastgele veri: bot kâr ETMEMELİ (sağlık testi)
  python run_backtest.py --csv data/EURUSD_M5.csv --csv data/XAUUSD_M5.csv   # dosya adı = sembol_...
"""
import argparse
import os
from collections import defaultdict

from ictbot import config as C
from ictbot.backtest import run_backtest, metrics, split_oos
from ictbot.data import load_csv, synthetic

ap = argparse.ArgumentParser()
ap.add_argument("--config", default="config.toml")
ap.add_argument("--csv", action="append", default=[])
ap.add_argument("--synthetic", action="store_true")
ap.add_argument("--days", type=int, default=250)
a = ap.parse_args()

cfg = C.load(a.config)
data = {}
if a.synthetic:
    for i, s in enumerate(cfg["general"]["symbols"]):
        sp = cfg["specs"][s]
        start = 2000.0 if s == "XAUUSD" else 1.10
        data[s] = synthetic(a.days, start, seed=i + 1, daily_vol=0.006, tick=sp.tick_size)
for p in a.csv:
    sym = os.path.basename(p).split("_")[0].upper()
    data[sym] = load_csv(p, cfg["general"]["server_offset"])
if not data:
    ap.error("--csv veya --synthetic ver")

bp = cfg["backtest"]
trades, curve, skipped = run_backtest(data, cfg["specs"], cfg["strategy"], cfg["risk"], bp)
print("== TOPLAM ==", metrics(trades, curve, bp.start_equity))
ins, oos = split_oos(trades, curve, bp.start_equity)
print("in-sample  (ilk %70):", ins)
print("out-of-sample (son %30):", oos)
by = defaultdict(list)
for t in trades:
    by[(t.symbol)].append(t)
for k, v in sorted(by.items()):
    print(f"  {k}: n={len(v)} avgR={sum(t.r for t in v)/len(v):.2f} pnl={sum(t.pnl for t in v):.0f}")
bw = defaultdict(list)
for t in trades:
    bw[t.window].append(t)
for k, v in sorted(bw.items()):
    print(f"  {k}: n={len(v)} avgR={sum(t.r for t in v)/len(v):.2f}")
print("atlanan sinyaller:", skipped)
