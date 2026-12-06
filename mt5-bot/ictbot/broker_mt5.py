"""Thin MetaTrader5 wrapper. Windows only (the official `MetaTrader5` package).
`mt5` can be injected so tests run with a fake module on any OS."""
from __future__ import annotations

import calendar
from datetime import datetime, timezone

from .models import Bar, Signal, SymbolSpec
from .sessions import ny_to_server, server_to_ny

ACCOUNT_DEMO, ACCOUNT_CONTEST, ACCOUNT_REAL = 0, 1, 2


class BrokerError(RuntimeError):
    pass


class MT5Broker:
    def __init__(self, server_offset, magic: int, symbol_map: dict | None = None, mt5=None):
        if mt5 is None:
            try:
                import MetaTrader5 as mt5  # type: ignore
            except ImportError as e:
                raise BrokerError("MetaTrader5 paketi yok. Windows'ta: pip install MetaTrader5") from e
        self.mt5 = mt5
        self.offset = server_offset
        self.magic = magic
        self.map = symbol_map or {}

    # ---- connection ----
    def connect(self, login=None, password=None, server=None, path=None):
        kw = {k: v for k, v in dict(path=path, login=login, password=password, server=server).items() if v}
        if not self.mt5.initialize(**kw):
            raise BrokerError(f"initialize failed: {self.mt5.last_error()}")
        if self.mt5.account_info() is None:
            raise BrokerError("MT5 terminalinde hesaba giriş yapılmamış")

    def shutdown(self):
        self.mt5.shutdown()

    def account_kind(self) -> str:
        m = self.mt5.account_info().trade_mode
        return {ACCOUNT_DEMO: "demo", ACCOUNT_CONTEST: "demo", ACCOUNT_REAL: "live"}.get(m, "unknown")

    def equity(self) -> float:
        return float(self.mt5.account_info().equity)

    def sym(self, name: str) -> str:
        return self.map.get(name, name)

    # ---- market data ----
    def spec(self, name: str) -> SymbolSpec:
        s = self.sym(name)
        if not self.mt5.symbol_select(s, True):
            raise BrokerError(f"sembol yok/seçilemedi: {s}")
        i = self.mt5.symbol_info(s)
        tick = self.mt5.symbol_info_tick(s)
        spread = (tick.ask - tick.bid) if tick else i.spread * i.point
        return SymbolSpec(name, i.trade_tick_size, i.trade_tick_value, i.volume_min, i.volume_max,
                          i.volume_step, spread, i.digits)

    def closed_bars(self, name: str, n: int) -> list[Bar]:
        """Last n CLOSED M5 bars (position 1.. skips the forming candle), NY time."""
        rates = self.mt5.copy_rates_from_pos(self.sym(name), self.mt5.TIMEFRAME_M5, 1, n)
        if rates is None:
            raise BrokerError(f"copy_rates failed: {self.mt5.last_error()}")
        out = []
        for r in rates:
            t = server_to_ny(datetime.fromtimestamp(int(r["time"]), timezone.utc).replace(tzinfo=None), self.offset)
            out.append(Bar(t, float(r["open"]), float(r["high"]), float(r["low"]), float(r["close"]),
                           float(r["tick_volume"])))
        return out

    # ---- orders ----
    def _send(self, req: dict):
        res = self.mt5.order_send(req)
        if res is None or res.retcode != self.mt5.TRADE_RETCODE_DONE:
            raise BrokerError(f"order_send rejected: {getattr(res, 'retcode', None)} "
                              f"{getattr(res, 'comment', '')} req={req}")
        return res

    def place_limit(self, sig: Signal, lots: float, spec: SymbolSpec):
        s = self.sym(sig.symbol)
        m = self.mt5
        exp = calendar.timegm(ny_to_server(sig.expires, self.offset).timetuple())
        req = {
            "action": m.TRADE_ACTION_PENDING,
            "symbol": s,
            "volume": lots,
            "type": m.ORDER_TYPE_BUY_LIMIT if sig.side == "long" else m.ORDER_TYPE_SELL_LIMIT,
            "price": round(sig.entry, spec.digits),
            "sl": round(sig.sl, spec.digits),
            "tp": round(sig.tp, spec.digits),
            "deviation": 10,
            "magic": self.magic,
            "comment": f"ict {sig.window}"[:30],
            "type_time": m.ORDER_TIME_SPECIFIED,
            "expiration": exp,
            "type_filling": m.ORDER_FILLING_RETURN,
        }
        return self._send(req)

    def pendings(self):
        return [o for o in (self.mt5.orders_get() or []) if o.magic == self.magic]

    def positions(self):
        return [p for p in (self.mt5.positions_get() or []) if p.magic == self.magic]

    def cancel_pending(self, order):
        return self._send({"action": self.mt5.TRADE_ACTION_REMOVE, "order": order.ticket})

    def close_position(self, pos):
        m = self.mt5
        tick = m.symbol_info_tick(pos.symbol)
        is_buy = pos.type == m.POSITION_TYPE_BUY
        return self._send({
            "action": m.TRADE_ACTION_DEAL, "symbol": pos.symbol, "volume": pos.volume,
            "type": m.ORDER_TYPE_SELL if is_buy else m.ORDER_TYPE_BUY,
            "position": pos.ticket, "price": tick.bid if is_buy else tick.ask,
            "deviation": 20, "magic": self.magic, "comment": "ict flat",
            "type_filling": m.ORDER_FILLING_IOC,
        })
