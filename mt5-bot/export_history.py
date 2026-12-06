"""Windows'ta MT5 açıkken geçmiş M5 veriyi CSV'ye döker (backtest için):
    python export_history.py EURUSD GBPUSD XAUUSD --bars 100000
Çıktı: data/EURUSD_M5.csv  (sunucu saatiyle; run_backtest server_offset'i config'den uygular)"""
import argparse
import csv
from datetime import datetime, timezone

import MetaTrader5 as mt5

ap = argparse.ArgumentParser()
ap.add_argument("symbols", nargs="+")
ap.add_argument("--bars", type=int, default=100000)
a = ap.parse_args()
assert mt5.initialize(), mt5.last_error()
for s in a.symbols:
    mt5.symbol_select(s, True)
    r = mt5.copy_rates_from_pos(s, mt5.TIMEFRAME_M5, 1, a.bars)
    if r is None:
        print(s, "veri yok", mt5.last_error()); continue
    with open(f"data/{s}_M5.csv", "w", newline="") as f:
        w = csv.writer(f); w.writerow(["time", "open", "high", "low", "close", "tick_volume"])
        for x in r:
            w.writerow([datetime.fromtimestamp(int(x["time"]), timezone.utc).strftime("%Y-%m-%d %H:%M:%S"),
                        x["open"], x["high"], x["low"], x["close"], x["tick_volume"]])
    print(s, len(r), "bar")
mt5.shutdown()
