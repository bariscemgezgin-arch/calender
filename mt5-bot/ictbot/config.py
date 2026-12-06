from __future__ import annotations

import tomllib
from dataclasses import fields

from .backtest import BtParams
from .models import SymbolSpec
from .risk import RiskParams
from .strategy import StrategyParams


def _pick(cls, d: dict):
    names = {f.name for f in fields(cls)}
    return cls(**{k: v for k, v in d.items() if k in names})


def load(path: str = "config.toml"):
    with open(path, "rb") as f:
        raw = tomllib.load(f)
    st = dict(raw.get("strategy", {}))
    wins = st.pop("windows", None)
    sp = _pick(StrategyParams, st)
    if wins:
        sp.windows = {k: tuple(v) for k, v in wins.items()}
    specs = {n: SymbolSpec(name=n, **d) for n, d in raw.get("specs", {}).items()}
    return {
        "general": raw["general"],
        "risk": _pick(RiskParams, raw.get("risk", {})),
        "strategy": sp,
        "backtest": _pick(BtParams, raw.get("backtest", {})),
        "specs": specs,
        "symbol_map": raw.get("symbol_map", {}),
    }
