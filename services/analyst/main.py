import os
# Force CPU and silence logs
os.environ["CUDA_VISIBLE_DEVICES"] = "-1"
os.environ["TF_CPP_MIN_LOG_LEVEL"] = "3"

import tensorflow as tf
tf.config.set_visible_devices([], 'GPU')

import json
import time
import threading
import asyncio
import redis.asyncio as redis
import pandas as pd
import pandas_ta as ta
import numpy as np
from datetime import datetime, timedelta, timezone

from tensorflow.keras import layers, models, Input
from tensorflow.keras.optimizers import Adam
from alpaca.data.historical import CryptoHistoricalDataClient
from alpaca.data.requests import CryptoBarsRequest
from alpaca.data.timeframe import TimeFrame

# --- LOAD ENV VARIABLES ---
def get_env_float(key, default):
    return float(os.getenv(key, default))

def get_env_int(key, default):
    return int(os.getenv(key, default))

# CHANGED: Now using SYMBOL consistently
SYMBOL = os.getenv("SYMBOL", "ETH/USD")
LOOKBACK_STEPS = get_env_int("LOOKBACK_STEPS", 30)
MODEL_PATH = os.getenv("MODEL_PATH", "transformer_model.keras")
TRAINING_DAYS = get_env_int("TRAINING_DAYS", 3)
TRAINING_EPOCHS = get_env_int("TRAINING_EPOCHS", 20)
BATCH_SIZE = get_env_int("TRAINING_BATCH_SIZE", 32)
LEARNING_RATE = get_env_float("LEARNING_RATE", 0.0001)
RETRAIN_INTERVAL = get_env_int("RETRAIN_INTERVAL", 86400)

FEATURE_COLS = ["returns", "rsi_norm", "ema_spread", "vol_change"]

# --- TRANSFORMER BLOCK ---
def transformer_encoder(inputs, head_size, num_heads, ff_dim, dropout=0):
    x = layers.LayerNormalization(epsilon=1e-6)(inputs)
    x = layers.MultiHeadAttention(key_dim=head_size, num_heads=num_heads, dropout=dropout)(x, x)
    res = x + inputs
    x = layers.LayerNormalization(epsilon=1e-6)(res)
    x = layers.Conv1D(filters=ff_dim, kernel_size=1, activation="relu")(x)
    x = layers.Conv1D(filters=inputs.shape[-1], kernel_size=1)(x)
    return x + res

def build_transformer_model(input_shape):
    inputs = Input(shape=input_shape)
    x = inputs
    for _ in range(2):
        x = transformer_encoder(x, head_size=64, num_heads=4, ff_dim=64, dropout=0.1)
    x = layers.GlobalAveragePooling1D()(x)
    x = layers.Dense(32, activation="relu")(x)
    outputs = layers.Dense(1, activation="sigmoid")(x)
    return models.Model(inputs, outputs)

# --- 1. BACKGROUND TRAINER ---
def background_trainer(analyst_instance):
    while True:
        time.sleep(5)
        print(f"[*] Background Trainer: Training {SYMBOL} on {TRAINING_DAYS} days...")
        try:
            client = CryptoHistoricalDataClient(os.getenv('ALPACA_API_KEY'), os.getenv('ALPACA_SECRET_KEY'))
            bars = client.get_crypto_bars(CryptoBarsRequest(
                symbol_or_symbols=[SYMBOL], 
                timeframe=TimeFrame.Minute, 
                start=datetime.now(timezone.utc) - timedelta(days=TRAINING_DAYS)
            ))
            df = bars.df.xs(SYMBOL)
            
            # Feature Engineering
            df['returns'] = df['close'].pct_change()
            df['vol_change'] = df['volume'].pct_change()
            df['rsi_norm'] = (ta.rsi(df['close'], length=14) - 50) / 50
            df['ema_spread'] = (ta.ema(df['close'], 20) - ta.ema(df['close'], 50)) / ta.ema(df['close'], 50)
            df['target'] = (df['close'].shift(-5) > df['close']).astype(int)
            df = df.dropna().replace([np.inf, -np.inf], 0)

            X, y = [], []
            data_array = df[FEATURE_COLS].values
            target_array = df['target'].values

            for i in range(LOOKBACK_STEPS, len(data_array)):
                window = data_array[i-LOOKBACK_STEPS:i]
                window_mean = window.mean(axis=0)
                window_std = window.std(axis=0) + 1e-9
                X.append((window - window_mean) / window_std)
                y.append(target_array[i])
            
            X, y = np.array(X), np.array(y)
            model = build_transformer_model((X.shape[1], X.shape[2]))
            model.compile(optimizer=Adam(learning_rate=LEARNING_RATE), loss='binary_crossentropy')
            
            model.fit(X, y, epochs=TRAINING_EPOCHS, batch_size=BATCH_SIZE, verbose=0)
            model.save(MODEL_PATH)
            
            print(f"--- SUCCESS: {SYMBOL} MODEL UPDATED ---")
            analyst_instance.load_model()
        except Exception as e:
            print(f"[!] Trainer Error: {e}")
        
        time.sleep(RETRAIN_INTERVAL)

# --- 2. STRATEGY ANALYST ---
class StrategyAnalyst:
    def __init__(self):
        self.data_client = CryptoHistoricalDataClient(os.getenv("ALPACA_API_KEY"), os.getenv("ALPACA_SECRET_KEY"))
        self.r = redis.Redis(host=os.getenv("REDIS_HOST", "redis"), decode_responses=True)
        self.model = None
        self.load_model()

    def load_model(self):
        if os.path.exists(MODEL_PATH):
            try:
                self.model = models.load_model(MODEL_PATH)
                print(f"[*] Transformer Model Loaded: {MODEL_PATH}")
            except Exception as e:
                print(f"[!] Load Error: {e}")

    async def fetch_history(self, symbol):
        try:
            request_params = CryptoBarsRequest(
                symbol_or_symbols=[symbol], 
                timeframe=TimeFrame.Minute, 
                start=datetime.now(timezone.utc) - timedelta(hours=3)
            )
            bars = self.data_client.get_crypto_bars(request_params)
            return bars.df.xs(symbol)
        except: return pd.DataFrame()

    def compute_indicators(self, df):
        if len(df) < 50: return df
        df = df.copy()
        df["close"] = pd.to_numeric(df["close"])
        df["EMA_20"] = ta.ema(df["close"], 20)
        df["EMA_50"] = ta.ema(df["close"], 50)
        macd = ta.macd(df["close"])
        if macd is not None: df = pd.concat([df, macd], axis=1)
        df["RSI"] = ta.rsi(df["close"], 14)
        
        df['returns'] = df['close'].pct_change()
        df['vol_change'] = df['volume'].pct_change()
        df['rsi_norm'] = (df['RSI'] - 50) / 50
        df['ema_spread'] = (df['EMA_20'] - df['EMA_50']) / df['EMA_50']
        
        h, l = df['high'].max(), df['low'].min()
        d = h - l
        df['fib_0'], df['fib_618'] = h, h - (0.618 * d)
        return df

    def get_prediction(self, df):
        if self.model is None or len(df) < LOOKBACK_STEPS: 
            return 0.5 
        try:
            window = df[FEATURE_COLS].tail(LOOKBACK_STEPS).replace([np.inf, -np.inf], 0).fillna(0).values
            mean = window.mean(axis=0)
            std = window.std(axis=0) + 1e-9
            scaled_window = (window - mean) / std
            
            model_input = np.reshape(scaled_window, (1, LOOKBACK_STEPS, len(FEATURE_COLS)))
            prediction = self.model.predict(model_input, verbose=0)
            return float(prediction[0][0])
        except Exception as e:
            print(f"[!] Prediction error: {e}")
            return 0.5

    async def run(self):
        pubsub = self.r.pubsub()
        await pubsub.subscribe("market_ticks")
        print(f"[*] Analyst Service Active for {SYMBOL}...")

        async for message in pubsub.listen():
            if message['type'] == 'message':
                try:
                    data = json.loads(message['data'])
                    symbol = data['symbol']
                    # Ensure we only process the symbol we are tracking
                    if symbol != SYMBOL: continue 

                    df = self.compute_indicators(await self.fetch_history(symbol))
                    if df.empty or "ema_spread" not in df.columns: continue

                    ml_score = self.get_prediction(df)
                    latest = df.iloc[-1]
                    
                    analysis_payload = {
                        "symbol": symbol,
                        "indicators": {
                            "ema_20": round(float(latest["EMA_20"]), 2), 
                            "ema_50": round(float(latest["EMA_50"]), 2),
                            "macd": round(float(latest["MACD_12_26_9"]), 4), 
                            "rsi": round(float(latest["RSI"]), 2),
                            "fibonacci": {"level_0": round(float(latest["fib_0"]), 2), "level_618": round(float(latest["fib_618"]), 2)}
                        },
                        "ml_confidence": round(float(ml_score), 4)
                    }
                    await self.r.set(f"analysis:{symbol}", json.dumps(analysis_payload))
                    print(f"[*] {symbol} | Price: {latest['close']:.2f} | Attention: {ml_score:.4f}")
                except Exception as e:
                    print(f"[!] Loop error: {e}")

if __name__ == "__main__":
    analyst_service = StrategyAnalyst()
    threading.Thread(target=background_trainer, args=(analyst_service,), daemon=True).start()
    asyncio.run(analyst_service.run())
