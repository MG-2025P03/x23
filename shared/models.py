from pydantic import BaseModel
from typing import Literal

class Tick(BaseModel):
    symbol: str
    bid: float
    ask: float
    time: str

class TradeSignal(BaseModel):
    symbol: str
    action: Literal["BUY", "SELL", "HOLD"]
    confidence: float
    sl_offset: float  # Price distance for Stop Loss
    tp_offset: float  # Price distance for Take Profit
    reason: str
