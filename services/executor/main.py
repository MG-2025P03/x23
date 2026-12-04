import os
import json
import asyncio
import redis.asyncio as redis
from alpaca.trading.client import TradingClient
from alpaca.trading.requests import MarketOrderRequest
from alpaca.trading.enums import OrderSide, TimeInForce
from datetime import datetime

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
            if action == "BUY":
                account = self.client.get_account()
                
                # CRITICAL FIX: Use non_marginable_buying_power for Crypto
                # regular 'buying_power' includes margin which cannot be used for crypto.
                available_cash = float(account.non_marginable_buying_power)
                
                if available_cash <= 0:
                    print(f"[{now}] [SKIP] {symbol} BUY aborted: No non-marginable buying power available.", flush=True)
                    return None

                # 1. Calculate desired spend based on percentage
                cash_to_spend = available_cash * self.trade_percent
                
                # 2. SAFETY TRAP: Alpaca requires a buffer for Market Orders (usually 1-5%)
                # If we try to use 100% of available cash, the order will fail due to 
                # price volatility protection. We cap it at 95% of actual available cash.
                max_safe_spend = available_cash * 0.95
                if cash_to_spend > max_safe_spend:
                    cash_to_spend = max_safe_spend

                # 3. MINIMUM NOTIONAL CHECK
                if cash_to_spend < self.min_notional:
                    print(f"[{now}] [SKIP] Calculated value {cash_to_spend:.2f} is below min {self.min_notional}", flush=True)
                    return None

                qty = round(cash_to_spend / price, 4)
                
                if qty <= 0:
                    print(f"[{now}] [SKIP] {symbol} Qty rounded to 0.", flush=True)
                    return None

                print(f"[{now}] [CALC] Buying {qty} {symbol} (Est. Cost: {cash_to_spend:.2f} | Avail: {available_cash:.2f})", flush=True)

            else:
                qty = self.get_position_qty(symbol)
                
                if qty is None:
                    print(f"[{now}] [SKIP] No open position found for {symbol}.", flush=True)
                    return None
                
                # --- MINIMUM NOTIONAL CHECK (SELL) ---
                cost_basis = float(qty) * price
                if cost_basis < self.min_notional:
                    print(f"[{now}] [SKIP] {symbol} SELL aborted: Value {cost_basis:.2f} < min {self.min_notional}", flush=True)
                    return None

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
            sig = json.loads(message['data'])
            executor.place_order(sig['symbol'], sig['action'], float(sig['price']))

if __name__ == "__main__":
    asyncio.run(run_executor())
