import os
import json
import asyncio
import redis.asyncio as redis
from alpaca.trading.client import TradingClient
from alpaca.trading.requests import MarketOrderRequest
from alpaca.trading.enums import OrderSide, TimeInForce
from datetime import datetime
from shared.execution import (
    calculate_buy_order_size,
    calculate_sell_quantity,
    parse_executable_signal,
)

class AlpacaExecutor:
    def __init__(self):
        api_key = os.getenv("ALPACA_API_KEY")
        secret_key = os.getenv("ALPACA_SECRET_KEY")
        self.client = TradingClient(api_key=api_key, secret_key=secret_key, paper=True)
        
        # Config Variables
        self.trade_percent = float(os.getenv("TRADE_PERCENTAGE", "0.10"))
        self.min_notional = float(os.getenv("MIN_NOTIONAL", "10.0"))

    def get_now(self):
        """Returns the current timestamp for logging"""
        return datetime.now().strftime("%Y%m%d %H:%M:%S")

    def get_position_qty(self, symbol):
        """Helper to find position even if symbol format differs (ETH/USD vs ETHUSD)"""
        try:
            pos = self.client.get_open_position(symbol)
            return pos.qty
        except Exception:
            positions = self.client.get_all_positions()
            clean_search = symbol.replace("/", "")
            for p in positions:
                if p.symbol.replace("/", "") == clean_search:
                    return p.qty
            return None

    def place_order(self, symbol, action, price):
        now = self.get_now()
        try:
            if action not in ("BUY", "SELL"):
                print(f"[{now}] [SKIP] Unsupported trade action: {action}", flush=True)
                return None

            if action == "BUY":
                account = self.client.get_account()
                available_cash = float(account.non_marginable_buying_power)
                if available_cash <= 0:
                    print(f"[{now}] [SKIP] {symbol} BUY aborted: No non-marginable buying power available.", flush=True)
                    return None

                size = calculate_buy_order_size(available_cash, self.trade_percent, price, self.min_notional)
                if size is None:
                    print(f"[{now}] [SKIP] Calculated buy value is below min {self.min_notional}", flush=True)
                    return None

                qty = size.quantity
                print(f"[{now}] [CALC] Buying {qty} {symbol} (Est. Cost: {size.notional:.2f} | Avail: {available_cash:.2f})", flush=True)

            else:
                position_qty = self.get_position_qty(symbol)
                qty = calculate_sell_quantity(position_qty, price, self.min_notional)
                if qty is None:
                    print(f"[{now}] [SKIP] No eligible position value for {symbol}.", flush=True)
                    return None

                cost_basis = float(qty) * price
                print(f"[{now}] [CALC] Selling {qty} {symbol} (Value: {cost_basis:.2f})", flush=True)

            # Submit Order
            order_request = MarketOrderRequest(
                symbol=symbol.replace("/", ""), # Ensure symbol is clean for Alpaca
                qty=qty,
                side=OrderSide.BUY if action == "BUY" else OrderSide.SELL,
                time_in_force=TimeInForce.GTC
            )

            order = self.client.submit_order(order_data=order_request)
            print(f"[{now}] [SUCCESS] {action} {qty} {symbol} executed.", flush=True)
            return order

        except Exception as e:
            # This trap catches the "insufficient balance" JSON error from Alpaca
            print(f"[{now}] [TRADE ERROR] {e}", flush=True)
            return None

async def run_executor():
    r = redis.Redis(host=os.getenv("REDIS_HOST", "redis"), decode_responses=True)
    pubsub = r.pubsub()
    await pubsub.subscribe("trade_signals")
    
    executor = AlpacaExecutor()
    print(f"[{executor.get_now()}] [*] Executor Active. Min Notional: {executor.min_notional}", flush=True)

    async for message in pubsub.listen():
        if message['type'] == 'message':
            try:
                signal = parse_executable_signal(json.loads(message['data']))
            except (TypeError, ValueError) as error:
                print(f"[!] Invalid trade signal skipped: {error}", flush=True)
                continue
            executor.place_order(signal.symbol, signal.action, signal.price)

if __name__ == "__main__":
    asyncio.run(run_executor())
