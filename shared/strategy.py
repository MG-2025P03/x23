from dataclasses import dataclass
from typing import Mapping


@dataclass(frozen=True)
class StrategyRules:
    enabled: bool = True
    stop_loss_enabled: bool = True
    stop_loss_threshold: float = -2.0
    rsi_exit_enabled: bool = True
    rsi_overbought: float = 70.0
    position_check_enabled: bool = True
    fibonacci_enabled: bool = True
    transformer_buy_threshold: float = 0.52
    transformer_sell_threshold: float = 0.45
    min_profit: float = 0.2
    sell_override_enabled: bool = True
    macd_threshold_buy: float = 2.0


@dataclass(frozen=True)
class StrategyResult:
    action: str
    reason: str


def apply_strategy_rules(
    decision: Mapping[str, object],
    current_price: float,
    current_profit_pct: float | None,
    indicators: Mapping[str, object] | None,
    position_owned: bool,
    rules: StrategyRules,
) -> StrategyResult:
    action = str(decision.get("action", "HOLD")).upper()

    if not rules.enabled:
        return StrategyResult(action, "rules_disabled")
    if not indicators:
        return StrategyResult("HOLD", "analysis_unavailable")

    rsi = float(indicators.get("rsi", 50))
    macd = float(indicators.get("macd", 0))
    ema_20 = float(indicators.get("ema_20", 0))
    ema_50 = float(indicators.get("ema_50", 0))
    fibonacci = indicators.get("fibonacci", {})
    fib = fibonacci if isinstance(fibonacci, Mapping) else {}
    fib_0 = float(fib.get("level_0", 0))
    fib_618 = float(fib.get("level_618", 0))
    ml_score = float(indicators.get("ml_confidence", 0.5))

    if (
        rules.stop_loss_enabled
        and current_profit_pct is not None
        and current_profit_pct <= rules.stop_loss_threshold
    ):
        return StrategyResult("SELL", "stop_loss_triggered")

    if (
        rules.rsi_exit_enabled
        and current_profit_pct is not None
        and rsi >= rules.rsi_overbought
    ):
        return StrategyResult("SELL", "rsi_overbought")

    if action == "BUY":
        if position_owned and rules.position_check_enabled:
            return StrategyResult("HOLD", "position_already_open")

        buy_conditions_met = (
            rules.fibonacci_enabled
            and ema_20 > ema_50
            and fib_618 <= current_price <= fib_0
            and rsi > 40
            and macd > rules.macd_threshold_buy
            and ml_score >= rules.transformer_buy_threshold
        )
        if buy_conditions_met:
            return StrategyResult("BUY", "buy_conditions_confirmed")
        return StrategyResult("HOLD", "buy_conditions_not_met")

    if action == "SELL":
        if current_profit_pct is None:
            return StrategyResult("HOLD", "no_open_position")

        in_profit = current_profit_pct >= rules.min_profit
        very_bearish = ml_score < rules.transformer_sell_threshold
        broken_fibonacci = current_price < fib_618
        if rules.sell_override_enabled:
            if in_profit:
                return StrategyResult("SELL", "profit_threshold_reached")
            if very_bearish:
                return StrategyResult("SELL", "bearish_model_signal")
            if broken_fibonacci:
                return StrategyResult("SELL", "fibonacci_support_broken")
            return StrategyResult("HOLD", "sell_blocked_by_override")
        return StrategyResult("SELL", "sell_override_disabled")

    return StrategyResult(action, "decision_unchanged")
