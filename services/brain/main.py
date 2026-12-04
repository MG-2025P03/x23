import os
import json
import asyncio
import requests
import redis.asyncio as redis
from alpaca.trading.client import TradingClient
from ddgs import DDGS
from datetime import datetime

# Helper to handle string-to-boolean conversion from .env
def as_bool(value):
    return str(value).lower() in ("true", "1", "yes", "on")

class TradingBrain:
    def __init__(self):
        # API Setup
        self.alpaca = TradingClient(os.getenv("ALPACA_API_KEY"), os.getenv("ALPACA_SECRET_KEY"), paper=True)
        self.ollama_url = os.getenv("OLLAMA_HOST", "http://host.docker.internal:11434/api/generate")
        self.model = os.getenv("LLM_MODEL", "llama3")

        # Toggle Loading
        self.global_rules = as_bool(os.getenv("RULES_ENABLED", "True"))
        self.rule_buy_profit = as_bool(os.getenv("RULE_BUY_PROFIT", "True"))
        self.rule_sell_profit = as_bool(os.getenv("RULE_SELL_PROFIT", "True"))
        self.rule_position = as_bool(os.getenv("RULE_POSITION_CHECK", "True"))
        self.rule_news = as_bool(os.getenv("RULE_NEWS_SENTIMENT", "True"))
        self.rule_rsi = as_bool(os.getenv("RULE_RSI", "True"))
        self.rule_stop_loss = as_bool(os.getenv("RULE_STOP_LOSS", "True"))
        self.rule_ema = as_bool(os.getenv("RULE_EMA", "True"))
        self.rule_fibonacci = as_bool(os.getenv("RULE_FIBONACCI", "True"))

        self.min_profit = float(os.getenv("MIN_PROFIT_THRESHOLD", "0.05"))
        self.min_ml_conf = float(os.getenv("MIN_ML_CONFIDENCE", "0.60"))
        self.max_rsi = float(os.getenv("MAX_RSI_PURCHASE", "45.0"))
        self.stop_loss = float(os.getenv("STOP_LOSS_THRESHOLD", "-2.0"))
        
        # RSI Overrides
        self.rsi_oversold = float(os.getenv("RSI_OVERSOLD_BUY", "35.0"))
        self.rsi_overbought = float(os.getenv("RSI_OVERBOUGHT_SELL", "70.0"))
        self.macd_threshold_buy = float(os.getenv("MACD_THRESHOLD_BUY", "1.0"))

        print(f"[*] Brain Config: Global={self.global_rules}, News={self.rule_news}")

    def get_now(self):
        return datetime.now().strftime("%Y%m%d %H:%M")

    def get_news(self, symbol):
        if not self.rule_news:
            return "News rule disabled."
        search_term = symbol.split('/')[0] if '/' in symbol else symbol
        query = f"{search_term} crypto news"
        try:
            with DDGS() as ddgs:
                raw_results = list(ddgs.news(query, max_results=3))
                if not raw_results: return "No recent news found."
                return " | ".join([r['title'] for r in raw_results])
        except:
            return "News search failed."

    async def call_ollama(self, symbol, price, news, analysis_str):
        prompt = (
            f"Analyze {symbol} at {price}. \n"
            f"News: {news}. \n"
            f"Technicals & ML: {analysis_str}. \n"
            f"Return ONLY JSON: {{\"action\": \"BUY\", \"target_price\": 2800, \"sentiment\": \"bullish\"}}"
        )
        try:
            res = requests.post(self.ollama_url, json={
                "model": self.model, "prompt": prompt, "stream": False, "format": "json"
            }, timeout=15)
            return json.loads(res.json()['response'])
        except:
            return {"action": "HOLD", "sentiment": "neutral"}
        
    def get_position_details(self, symbol):
        try:
            positions = self.alpaca.get_all_positions()
            search_symbol = symbol.replace("/", "")
            for p in positions:
                if p.symbol.replace("/", "") == search_symbol:
                    return True, float(p.qty), float(p.avg_entry_price)
            return False, 0, 0
        except:
            return False, 0, 0

    def apply_rules(self, symbol, current_price, decision, current_profit_pct=None, indicators=None):
        action = decision.get("action", "HOLD").upper()
        sentiment = decision.get("sentiment", "neutral").lower()

        if not self.global_rules or not indicators:
            return action
        
        # --- EXTRACT ALL INDICATORS ---
        rsi = float(indicators.get('rsi', 50))
        macd = float(indicators.get('macd', 0))
        ema_50 = float(indicators.get('ema_50', 0))
        fib = indicators.get('fibonacci', {})
        fib_618 = float(fib.get('level_618', 0))
        
        # --- 0. EMERGENCY & TECHNICAL SELLS (Highest Priority) ---
        if self.rule_stop_loss and current_profit_pct is not None and current_profit_pct <= self.stop_loss:
            print(f"[RULE] STOP LOSS TRIGGERED: {current_profit_pct:.2f}%")
            return "SELL"

        if self.rule_rsi and current_profit_pct is not None and rsi >= self.rsi_overbought:
            print(f"[RULE] RSI OVERBOUGHT ({rsi:.1f} >= {self.rsi_overbought}). Forcing SELL.")
            return "SELL"

        if self.rule_sell_profit and current_profit_pct is not None:
            if (current_profit_pct / 100) >= self.min_profit:
                print(f"[RULE] Take-Profit Triggered: {current_profit_pct:.2f}%")
                return "SELL"

        # --- 1. TECHNICAL & AI BUYS ---
        if self.rule_rsi and rsi <= self.rsi_oversold:
            owned, _, _ = self.get_position_details(symbol)
            if not owned:
                print(f"[RULE] RSI OVERSOLD ({rsi:.1f} <= {self.rsi_oversold}). Triggering Auto-BUY.")
                return "BUY"

        # --- 2. STANDARD AI/ML LOGIC (With Guardrails) ---
        if action == "BUY":
            profit_pct = None
            
            if self.rule_position:
                owned, qty, _ = self.get_position_details(symbol)
                if owned:
                    print(f"[RULE] Already own {qty} of {symbol}. Skipping BUY.")
                    return "HOLD"

            if self.rule_news and sentiment == "bearish":
                print(f"[RULE] News is bearish. Blocking AI BUY.")
                return "HOLD"

            # --- NEW EMA TREND FILTER ---
            if self.rule_ema and ema_50 > 0 and current_price < ema_50:
                print(f"[RULE] Price {current_price} < EMA50 {ema_50}. Blocking BUY (Bearish Trend).")
                return "HOLD"

            # --- NEW FIBONACCI FILTER ---
            if self.rule_fibonacci and fib_618 > 0 and current_price > fib_618:
                print(f"[RULE] Price {current_price} > Fib 0.618 {fib_618}. Blocking BUY (Overextended).")
                return "HOLD"

            # --- EXISTING TECHNICAL GUARDRAILS ---
            ml = float(indicators.get('ml_confidence', 0.5))
            if macd <= self.macd_threshold_buy:
                print(f"[RULE] MACD ({macd:.4f}) is positive. Allowing AI BUY.")
                return "BUY"
            if macd < 0:
                print(f"[RULE] MACD ({macd:.4f}) is negative. Blocking AI BUY.")
                return "HOLD"
            if rsi > self.max_rsi: 
                print(f"[RULE] RSI ({rsi:.1f}) > {self.max_rsi}. Blocking AI BUY.")
                return "HOLD"
            if ml < self.min_ml_conf:
                print(f"[RULE] ML Confidence ({ml*100:.1f}%) < {self.min_ml_conf*100}%. Blocking AI BUY.")
                return "HOLD"

        elif action == "SELL":
            if current_profit_pct is None: return "HOLD"
            ml = float(indicators.get('ml_confidence', 0.5))
            in_profit = (current_profit_pct / 100) >= self.min_profit
            very_bearish = ml < 0.35 or macd < -0.1
            if not in_profit and not very_bearish:
                print(f"[RULE] Blocking AI SELL: Profit {current_profit_pct:.2f}% low and ML not bearish enough.")
                return "HOLD"

        return action

async def run_brain():
    r = redis.Redis(host=os.getenv("REDIS_HOST", "redis"), decode_responses=True)
    pubsub = r.pubsub()
    await pubsub.subscribe("market_ticks")
    
    brain = TradingBrain()
    print(f"[{brain.get_now()}] [*] Brain Active...")

    async for message in pubsub.listen():
        if message['type'] == 'message':
            data = json.loads(message['data'])
            symbol, price = data['symbol'], float(data['bid'])
            now_ts = brain.get_now()

            owned, qty, entry_price = brain.get_position_details(symbol)
            profit_pct = ((price - entry_price) / entry_price) * 100 if owned else None

            if owned:
                color = "+" if profit_pct >= 0 else ""
                print(f"[{now_ts}] {symbol} | Owned: {qty:.2f} | E: {entry_price:.2f} | C: {price:.2f} | P: {color}{profit_pct:.2f}%", flush=True)
            else:
                print(f"[{now_ts}] [RECV] {symbol} @ {price} (No position)")

             # --- FETCH ENRICHED ANALYSIS ---
            raw_analysis = await r.get(f"analysis:{symbol}")
            analysis_str = "No technical data available"
            indicators_data = None
            
            if raw_analysis:
                analysis = json.loads(raw_analysis)
                ind = analysis.get('indicators', {})
                fib = ind.get('fibonacci', {})
                ml_conf = analysis.get('ml_confidence', 0.5)
                
                indicators_data = ind
                indicators_data['ml_confidence'] = ml_conf
                
                # Format string for LLM including new EMA and Fib
                analysis_str = (
                    f"EMA20: {ind.get('ema_20')}, EMA50: {ind.get('ema_50')}, "
                    f"MACD: {ind.get('macd')}, RSI: {ind.get('rsi')}, "
                    f"Fib_618: {fib.get('level_618')}, ML_Confidence: {ml_conf}"
                )
                
                print(f"[{now_ts}] [ANALYST] EMA50: {ind.get('ema_50')} | Fib618: {fib.get('level_618')} | | MACD: {ind.get('macd')} | RSI: {ind.get('rsi')} | ML: {ml_conf*100:.1f}%\n")


            news = brain.get_news(symbol) if brain.global_rules else "Disabled"
            # print(f"[{now_ts}] [NEWS] {news}\n")
            
            decision = await brain.call_ollama(symbol, price, news, analysis_str)
            final_action = brain.apply_rules(symbol, price, decision, profit_pct, indicators_data)

            if final_action in ["BUY", "SELL"]:
                await r.publish("trade_signals", json.dumps({"symbol": symbol, "action": final_action, "price": price}))
                print(f"[{now_ts}] !!! [SIGNAL] {final_action} !!!")

if __name__ == "__main__":
    asyncio.run(run_brain())
