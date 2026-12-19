from dataclasses import dataclass
import math
from collections.abc import Mapping


@dataclass(frozen=True)
class OrderSize:
    quantity: float
    notional: float


@dataclass(frozen=True)
class ExecutableSignal:
    symbol: str
    action: str
    price: float


def _finite_number(value: float, name: str) -> float:
    number = float(value)
    if not math.isfinite(number):
        raise ValueError(f"{name} must be finite")
    return number


def calculate_buy_order_size(
    available_cash: float,
    trade_percentage: float,
    price: float,
    min_notional: float,
) -> OrderSize | None:
    cash = _finite_number(available_cash, "available_cash")
    percentage = _finite_number(trade_percentage, "trade_percentage")
    unit_price = _finite_number(price, "price")
    minimum = _finite_number(min_notional, "min_notional")
    if unit_price <= 0 or percentage < 0 or minimum < 0:
        raise ValueError("price must be positive; percentage and minimum must be non-negative")
    if cash <= 0:
        return None

    notional = min(cash * percentage, cash * 0.95)
    if notional < minimum:
        return None

    quantity = round(notional / unit_price, 4)
    if quantity <= 0:
        return None
    return OrderSize(quantity=quantity, notional=notional)


def calculate_sell_quantity(
    position_quantity: float | None,
    price: float,
    min_notional: float,
) -> float | None:
    unit_price = _finite_number(price, "price")
    minimum = _finite_number(min_notional, "min_notional")
    if unit_price <= 0 or minimum < 0:
        raise ValueError("price must be positive and minimum must be non-negative")
    if position_quantity is None:
        return None

    quantity = _finite_number(position_quantity, "position_quantity")
    if quantity <= 0 or quantity * unit_price < minimum:
        return None
    return quantity


def parse_executable_signal(payload: Mapping[str, object]) -> ExecutableSignal:
    if not isinstance(payload, Mapping):
        raise ValueError("trade signal must be a JSON object")
    symbol = str(payload.get("symbol", "")).strip()
    action = str(payload.get("action", "")).upper()
    if not symbol:
        raise ValueError("signal symbol is required")
    if action not in ("BUY", "SELL"):
        raise ValueError("signal action must be BUY or SELL")

    raw_price = payload.get("price")
    if isinstance(raw_price, bool) or raw_price is None:
        raise ValueError("signal price must be a positive number")
    price = _finite_number(raw_price, "price")
    if price <= 0:
        raise ValueError("signal price must be a positive number")
    return ExecutableSignal(symbol=symbol, action=action, price=price)
