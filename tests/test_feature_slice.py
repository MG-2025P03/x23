import unittest

from demo import run_demo
from shared.execution import (
    calculate_buy_order_size,
    calculate_sell_quantity,
    parse_executable_signal,
)
from shared.strategy import StrategyRules, apply_strategy_rules


class StrategyTests(unittest.TestCase):
    def setUp(self):
        self.indicators = {
            "ema_20": 2540,
            "ema_50": 2500,
            "macd": 3,
            "rsi": 45,
            "fibonacci": {"level_0": 2560, "level_618": 2490},
            "ml_confidence": 0.74,
        }

    def decide(self, action="BUY", **kwargs):
        values = {
            "decision": {"action": action},
            "current_price": 2525,
            "current_profit_pct": None,
            "indicators": self.indicators,
            "position_owned": False,
            "rules": StrategyRules(),
        }
        values.update(kwargs)
        return apply_strategy_rules(**values)

    def test_bullish_buy_passes_all_guards(self):
        result = self.decide()
        self.assertEqual((result.action, result.reason), ("BUY", "buy_conditions_confirmed"))

    def test_buy_fails_closed_when_analysis_is_missing(self):
        result = self.decide(indicators=None)
        self.assertEqual((result.action, result.reason), ("HOLD", "analysis_unavailable"))

    def test_position_check_blocks_duplicate_buy(self):
        result = self.decide(position_owned=True)
        self.assertEqual((result.action, result.reason), ("HOLD", "position_already_open"))

    def test_stop_loss_overrides_model_hold(self):
        result = self.decide(action="HOLD", current_profit_pct=-2.0)
        self.assertEqual((result.action, result.reason), ("SELL", "stop_loss_triggered"))

    def test_sell_without_position_is_held(self):
        result = self.decide(action="SELL", current_profit_pct=None)
        self.assertEqual((result.action, result.reason), ("HOLD", "no_open_position"))

    def test_sell_override_blocks_weak_sell(self):
        result = self.decide(action="SELL", current_profit_pct=0.0)
        self.assertEqual((result.action, result.reason), ("HOLD", "sell_blocked_by_override"))

    def test_disabled_rules_preserve_model_decision(self):
        result = self.decide(rules=StrategyRules(enabled=False), indicators=None)
        self.assertEqual(result.action, "BUY")


class ExecutionTests(unittest.TestCase):
    def test_buy_size_respects_cash_buffer(self):
        size = calculate_buy_order_size(1000, 1.0, 50, 10)
        self.assertIsNotNone(size)
        self.assertEqual(size.notional, 950)
        self.assertEqual(size.quantity, 19)

    def test_buy_size_skips_below_minimum(self):
        self.assertIsNone(calculate_buy_order_size(100, 0.05, 10, 10))
        self.assertIsNone(calculate_buy_order_size(0, 0.5, 10, 10))

    def test_buy_size_rejects_non_positive_price(self):
        with self.assertRaises(ValueError):
            calculate_buy_order_size(100, 0.5, 0, 10)

    def test_sell_quantity_checks_position_and_minimum(self):
        self.assertIsNone(calculate_sell_quantity(None, 100, 10))
        self.assertIsNone(calculate_sell_quantity(0.01, 100, 10))
        self.assertEqual(calculate_sell_quantity(1.5, 100, 10), 1.5)

    def test_signal_validation_rejects_invalid_action_and_price(self):
        with self.assertRaises(ValueError):
            parse_executable_signal({"symbol": "ETH/USD", "action": "HOLD", "price": 100})
        with self.assertRaises(ValueError):
            parse_executable_signal({"symbol": "ETH/USD", "action": "BUY", "price": float("nan")})

    def test_end_to_end_offline_feature_slice(self):
        result = run_demo()
        self.assertEqual(result["rule_result"]["action"], "BUY")
        self.assertEqual(result["trade_signal"]["action"], "BUY")
        self.assertEqual(result["simulated_order"]["execution"], "SIMULATED - not submitted to Alpaca")
        self.assertGreater(result["simulated_order"]["quantity"], 0)


if __name__ == "__main__":
    unittest.main()
