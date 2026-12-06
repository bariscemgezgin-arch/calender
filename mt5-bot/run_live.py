"""Windows'ta, MT5 terminali açık ve hesaba girişli iken:
    python run_live.py            # config.toml içindeki mode'a göre (varsayılan dry_run)
"""
import argparse
import logging
import os

from ictbot import config as C
from ictbot.broker_mt5 import MT5Broker
from ictbot.live import LiveRunner

ap = argparse.ArgumentParser()
ap.add_argument("--config", default="config.toml")
a = ap.parse_args()
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s",
                    handlers=[logging.StreamHandler(), logging.FileHandler("bot.log", encoding="utf-8")])
cfg = C.load(a.config)
g = cfg["general"]
broker = MT5Broker(g["server_offset"], g["magic"], cfg["symbol_map"])
broker.connect(login=int(os.environ.get("MT5_LOGIN", 0)) or None,
               password=os.environ.get("MT5_PASSWORD"), server=os.environ.get("MT5_SERVER"))
LiveRunner(cfg, broker).run()
