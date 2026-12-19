import argparse
import json
from pathlib import Path

from shared.execution import calculate_buy_order_size, parse_executable_signal
from shared.strategy import StrategyRules, apply_strategy_rules


def run_demo() -> dict[str, object]:
    quote = {
        "symbol": "ETH/USD",
        "bid": 2525.0,
        "ask": 2526.0,
        "time": "2030-01-01T12:00:00+00:00",
    }
    analysis = {
        "ema_20": 2540.0,
        "ema_50": 2500.0,
        "macd": 3.0,
        "rsi": 45.0,
        "fibonacci": {"level_0": 2560.0, "level_618": 2490.0},
        "ml_confidence": 0.74,
        "source": "fixed demo fixture (not a live model prediction)",
    }

    strategy_result = apply_strategy_rules(
        decision={"action": "BUY"},
        current_price=quote["bid"],
        current_profit_pct=None,
        indicators=analysis,
        position_owned=False,
        rules=StrategyRules(),
    )
    signal_payload = {
        "symbol": quote["symbol"],
        "action": strategy_result.action,
        "price": quote["bid"],
    }
    signal = parse_executable_signal(signal_payload) if strategy_result.action in ("BUY", "SELL") else None
    order_size = (
        calculate_buy_order_size(
            available_cash=1000.0,
            trade_percentage=0.10,
            price=signal.price,
            min_notional=10.0,
        )
        if signal and signal.action == "BUY"
        else None
    )

    return {
        "mode": "offline deterministic demonstration; no external API or order is called",
        "quote": quote,
        "analysis_fixture": analysis,
        "simulated_ai_decision": {"action": "BUY"},
        "rule_result": {
            "action": strategy_result.action,
            "reason": strategy_result.reason,
        },
        "trade_signal": signal_payload if signal else None,
        "simulated_order": (
            {
                "symbol": signal.symbol,
                "side": signal.action,
                "quantity": order_size.quantity,
                "estimated_notional": round(order_size.notional, 2),
                "execution": "SIMULATED - not submitted to Alpaca",
            }
            if signal and order_size
            else None
        ),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the deterministic offline trading feature demo.")
    parser.add_argument("--output", type=Path, help="Optional path for the JSON demonstration evidence.")
    args = parser.parse_args()
    result = run_demo()
    rendered = json.dumps(result, indent=2)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered + "\n", encoding="utf-8")
    print(rendered)


if __name__ == "__main__":
    main()
