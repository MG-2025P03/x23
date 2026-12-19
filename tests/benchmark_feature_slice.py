import json
import statistics
import time

from shared.execution import calculate_buy_order_size
from shared.strategy import StrategyRules, apply_strategy_rules


def main(iterations: int = 10000) -> None:
    indicators = {
        "ema_20": 2540,
        "ema_50": 2500,
        "macd": 3,
        "rsi": 45,
        "fibonacci": {"level_0": 2560, "level_618": 2490},
        "ml_confidence": 0.74,
    }
    samples = []
    for _ in range(iterations):
        start = time.perf_counter_ns()
        result = apply_strategy_rules(
            {"action": "BUY"}, 2525, None, indicators, False, StrategyRules()
        )
        if result.action == "BUY":
            calculate_buy_order_size(1000, 0.1, 2525, 10)
        samples.append((time.perf_counter_ns() - start) / 1_000_000)

    ordered = sorted(samples)
    p95_index = min(len(ordered) - 1, int(len(ordered) * 0.95))
    print(
        json.dumps(
            {
                "iterations": iterations,
                "mean_ms": round(statistics.mean(samples), 6),
                "median_ms": round(statistics.median(samples), 6),
                "p95_ms": round(ordered[p95_index], 6),
                "measurement_scope": "in-process strategy gate plus pure buy sizing; excludes network and model inference",
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
