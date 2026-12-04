import os
import json
import asyncio
import redis.asyncio as redis
from alpaca.data.live import CryptoDataStream

async def run_ingestor():
    # 1. Immediate Start Signal
    print("[BOOT] Ingestor service is starting...", flush=True)

    # 2. Check Environment Variables
    api_key = os.getenv("ALPACA_API_KEY")
    secret_key = os.getenv("ALPACA_SECRET_KEY")
    
    if not api_key or not secret_key:
        print("[ERROR] Alpaca API Keys are missing! check your .env file.", flush=True)
        return

    # 3. Connect to Redis
    try:
        r = redis.Redis(host=os.getenv("REDIS_HOST", "redis"), decode_responses=True)
        await r.ping()
        print("[OK] Connected to Redis.", flush=True)
    except Exception as e:
        print(f"[ERROR] Could not connect to Redis: {e}", flush=True)
        return

    # 4. Initialize Alpaca Crypto Stream
    stream = CryptoDataStream(api_key, secret_key)
    # Retrieve symbol from .env, defaulting to ETH/USD if not found
    symbol = os.getenv("SYMBOL", "BTC/USD")

    async def handle_quote(data):
        try:
            tick_data = {
                "symbol": data.symbol,
                "bid": float(data.bid_price),
                "ask": float(data.ask_price),
                "time": data.timestamp.isoformat()
            }
            await r.publish("market_ticks", json.dumps(tick_data))
            print(f"[TICK] {data.symbol}: {data.bid_price} / {data.ask_price}", flush=True)
        except Exception as e:
            print(f"[ERROR] Callback error: {e}", flush=True)

    print(f"[*] Connecting to Alpaca for {symbol}...", flush=True)
    
    try:
        stream.subscribe_quotes(handle_quote, symbol)
        # Run forever
        await stream._run_forever()
    except Exception as e:
        print(f"[ERROR] Stream interrupted: {e}", flush=True)

if __name__ == "__main__":
    try:
        asyncio.run(run_ingestor())
    except KeyboardInterrupt:
        print("Shutting down...")
