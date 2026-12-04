import os
import json
import time
import threading
import asyncio
import redis.asyncio as redis
import pandas as pd
import pandas_ta as ta
import xgboost as xgb
from datetime import datetime, timedelta, timezone
from alpaca.data.historical import CryptoHistoricalDataClient
from alpaca.data.requests import CryptoBarsRequest
from alpaca.data.timeframe import TimeFrame

# --- 1. BACKGROUND TRAINER FUNCTION ---
def background_trainer(analyst_instance):
    while True:
        time.sleep(10)
        print("[*] Background Trainer: Starting 30-day retraining cycle...")
        
        try:
            client = CryptoHistoricalDataClient(os.getenv('ALPACA_API_KEY'), os.getenv('ALPACA_SECRET_KEY'))
            start_time = datetime.now(timezone.utc) - timedelta(days=30)
            end_time = datetime.now(timezone.utc)
            
            request_params = CryptoBarsRequest(
                symbol_or_symbols=['ETH/USD'],
                timeframe=TimeFrame.Minute,
                start=start_time,
                end=end_time
            )
            
            bars = client.get_crypto_bars(request_params)
            df = bars.df.xs('ETH/USD')
            
            # --- UPDATED FEATURE ENGINEERING ---
            df['SMA_20'] = ta.sma(df['close'], length=20)
            df['EMA_20'] = ta.ema(df['close'], length=20)
            df['EMA_50'] = ta.ema(df['close'], length=50) # Added EMA 50
            
            macd = ta.macd(df['close'])
            df = pd.concat([df, macd], axis=1)
            df['RSI'] = ta.rsi(df['close'], length=14)
            
            # Target: 1 if price is higher in 5 minutes
            df['target'] = (df['close'].shift(-5) > df['close']).astype(int)
            df = df.dropna()
            
            # Updated feature columns
            feature_cols = ["close", "SMA_20", "EMA_20", "EMA_50", "MACD_12_26_9", "RSI"]
            X = df[feature_cols]
            y = df['target']
            
            model = xgb.XGBClassifier()
            model.fit(X, y)
            
            model_path = 'deployed_model.ubj'
            model.save_model(model_path)
            print(f"--- SUCCESS: MODEL REFRESHED ---")
            
            analyst_instance.load_model()
            
        except Exception as e:
            print(f"[!] Background Trainer Error: {e}")
        
        time.sleep(86400)

# --- 2. STRATEGY ANALYST CLASS ---
class StrategyAnalyst:
    def __init__(self):
        self.data_client = CryptoHistoricalDataClient(
            os.getenv("ALPACA_API_KEY"), os.getenv("ALPACA_SECRET_KEY")
        )
        self.r = redis.Redis(host=os.getenv("REDIS_HOST", "redis"), decode_responses=True)
        self.model = None
        self.load_model()

    def load_model(self):
        model_path = "deployed_model.ubj"
        if os.path.exists(model_path):
            try:
                new_model = xgb.XGBClassifier()
                new_model.load_model(model_path)
                self.model = new_model
                print("[*] ML Model loaded/updated successfully.")
            except Exception as e:
                print(f"[!] Error loading model: {e}")

    async def fetch_history(self, symbol):
        end = datetime.now(timezone.utc)
        start = end - timedelta(hours=3) 
        try:
            request_params = CryptoBarsRequest(
                symbol_or_symbols=[symbol],
                timeframe=TimeFrame.Minute,
                start=start,
                end=end
            )
            bars = self.data_client.get_crypto_bars(request_params)
            if symbol in bars.df.index.get_level_values(0):
                return bars.df.xs(symbol)
            return pd.DataFrame()
        except Exception as e:
            print(f"[!] API Error fetching history: {e}")
            return pd.DataFrame()

    def compute_indicators(self, df):
        if df.empty or len(df) < 50: # Increased to 50 for EMA_50
            return df
        
        df = df.copy()
        df["close"] = pd.to_numeric(df["close"])
        
        # EMA Calculations
        df["SMA_20"] = ta.sma(df["close"], length=20)
        df["EMA_20"] = ta.ema(df["close"], length=20)
        df["EMA_50"] = ta.ema(df["close"], length=50) # Added EMA 50
        
        # MACD & RSI
        macd = ta.macd(df["close"])
        if macd is not None:
            df = pd.concat([df, macd], axis=1)
        df["RSI"] = ta.rsi(df["close"], length=14)

        # --- FIBONACCI RETRACEMENT (Based on High/Low of the window) ---
        high_price = df['high'].max()
        low_price = df['low'].min()
        diff = high_price - low_price
        
        df['fib_0'] = high_price
        df['fib_236'] = high_price - (0.236 * diff)
        df['fib_382'] = high_price - (0.382 * diff)
        df['fib_500'] = high_price - (0.500 * diff)
        df['fib_618'] = high_price - (0.618 * diff)
        df['fib_100'] = low_price

        return df

    def get_xgb_prediction(self, df):
        if self.model is None or df.empty:
            return 0.5 
        try:
            # Must match trainer features exactly
            feature_cols = ["close", "SMA_20", "EMA_20", "EMA_50", "MACD_12_26_9", "RSI"]
            if not all(col in df.columns for col in feature_cols):
                return 0.5

            latest_features = df[feature_cols].tail(1)
            probs = self.model.predict_proba(latest_features)
            return float(probs[0][1])
        except Exception as e:
            return 0.5

    async def run(self):
        pubsub = self.r.pubsub()
        await pubsub.subscribe("market_ticks")
        print("[*] Analyst Service Active...")

        async for message in pubsub.listen():
            if message['type'] == 'message':
                try:
                    data = json.loads(message['data'])
                    symbol = data['symbol']
                    
                    df_raw = await self.fetch_history(symbol)
                    df_enriched = self.compute_indicators(df_raw)
                    
                    if "SMA_20" not in df_enriched.columns or df_enriched.empty:
                        continue

                    ml_score = self.get_xgb_prediction(df_enriched)
                    latest = df_enriched.iloc[-1]
                    
                    analysis_payload = {
                        "symbol": symbol,
                        "indicators": {
                            "sma_20": round(float(latest["SMA_20"]), 2),
                            "ema_20": round(float(latest["EMA_20"]), 2),
                            "ema_50": round(float(latest["EMA_50"]), 2),
                            "macd": round(float(latest["MACD_12_26_9"]), 4),
                            "rsi": round(float(latest["RSI"]), 2),
                            "fibonacci": {
                                "level_0": round(float(latest["fib_0"]), 2),
                                "level_618": round(float(latest["fib_618"]), 2),
                                "level_100": round(float(latest["fib_100"]), 2)
                            }
                        },
                        "ml_confidence": round(float(ml_score), 4)
                    }
                    
                    await self.r.set(f"analysis:{symbol}", json.dumps(analysis_payload))
                    print(f"[*] {symbol} | RSI: {latest['RSI']:.1f} | EMA50: {latest['EMA_50']:.2f} | EMA20: {latest['EMA_20']:.2f} | FIBO0: {latest['fib_0']:.2f} | FIBO618: {latest['fib_618']:.2f} | FIBO100: {latest['fib_100']:.2f} | ML: {ml_score:.2f}")

                except Exception as e:
                    print(f"[!] Loop error: {e}")

if __name__ == "__main__":
    analyst_service = StrategyAnalyst()
    trainer_thread = threading.Thread(target=background_trainer, args=(analyst_service,), daemon=True)
    trainer_thread.start()
    
    try:
        asyncio.run(analyst_service.run())
    except KeyboardInterrupt:
        print("Shutting down...")
