import os
import pandas as pd
import pandas_ta as ta
import xgboost as xgb
from alpaca.data.historical import CryptoHistoricalDataClient
from alpaca.data.requests import CryptoBarsRequest
from alpaca.data.timeframe import TimeFrame
from datetime import datetime, timedelta, timezone

client = CryptoHistoricalDataClient(os.getenv('ALPACA_API_KEY'), os.getenv('ALPACA_SECRET_KEY'))
bars = client.get_crypto_bars(CryptoBarsRequest(symbol_or_symbols=['ETH/USD'], timeframe=TimeFrame.Minute, start=datetime.now(timezone.utc)-timedelta(days=3), end=datetime.now(timezone.utc)))
df = bars.df.xs('ETH/USD')
df['SMA_20'] = ta.sma(df['close'], length=20)
df['EMA_20'] = ta.ema(df['close'], length=20)
macd = ta.macd(df['close'])
df = pd.concat([df, macd], axis=1)
df['RSI'] = ta.rsi(df['close'], length=14)
df['target'] = (df['close'].shift(-5) > df['close']).astype(int)
df.dropna(inplace=True)
X = df[['close', 'SMA_20', 'EMA_20', 'MACD_12_26_9', 'RSI']]
y = df['target']
model = xgb.XGBClassifier()
model.fit(X, y)
model.save_model('real_model.bin')
print('--- SUCCESS: MODEL CREATED ---')