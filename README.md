# x23 Automated Trading Bot

x23 is a containerized crypto-market analysis and paper-trading project. Alpaca quote data enters through an event-driven pipeline, Redis carries quote and signal messages, an Analyst calculates technical features and Transformer confidence, a Brain combines those features with a language-model recommendation and deterministic rules, and an Executor sizes and submits accepted orders to Alpaca paper trading.

> **Trading safety:** service clients are constructed with `paper=True`. Do not use this prototype for live trading. The offline demo never calls a broker and does not use real credentials.

## Run the reproducible feature demo

Requires Python 3.12+ (the pure logic and demo use only the standard library).

```powershell
python demo.py
python -m unittest discover -s tests -v
python -m tests.benchmark_feature_slice
```

The demo exercises the same shared strategy gate and order-sizing helpers used by the Brain and Executor. It uses a fixed synthetic quote, analysis fixture, and decision; its simulated order is not sent to Alpaca. Recreate the captured evidence with:

```powershell
python demo.py --output docs\validation\demo_evidence.json
```

## Run the integrated containers

Requires Docker Desktop with Docker Compose. Create a local environment file from the template if one does not already exist:

```powershell
Copy-Item .env.example .env
```

Set `ALPACA_API_KEY` and `ALPACA_SECRET_KEY` in the local `.env` to **paper-account** credentials. Keep `.env` private; it is ignored by Git. Install and start the configured Ollama model on the host if Brain inference is required. Then run:

```powershell
docker compose up --build -d
docker compose logs -f ingestor analyst brain executor
docker compose down
```

The Brain container calls Ollama through `host.docker.internal:11434`. Compose service dependencies provide start ordering, not readiness checks. The production-style path requires Alpaca credentials, Redis, Ollama and provider access; live external integration was not part of the offline validation.

The Compose configuration and all four Docker images have been validated; each built image also passed a no-credentials import smoke test. The complete multi-service runtime and its external integrations have not been exercised.

## Main workflow and components

| Component | Role |
|---|---|
| Ingestor | Receives Alpaca crypto quotes and publishes `market_ticks`. |
| Analyst | Retrieves historical bars, calculates technical features, runs/retrains a Transformer, and stores `analysis:{symbol}`. |
| Brain | Reads quotes and analysis, checks account positions, requests news/LLM context, applies rule gates, and publishes accepted `trade_signals`. |
| Executor | Validates `BUY`/`SELL` signals, sizes orders against non-marginable buying power or an open position, and submits paper market orders. |
| Redis | Pub/sub channels and temporary analysis handoff. |

`shared/strategy.py` and `shared/execution.py` hold deterministic domain logic used by both service code and the offline demo. Docker builds use the repository root as the context so those shared modules are available in each container.

## Configuration and security

- Start from [.env.example](./.env.example); do not store real credentials in source control.
- `SYMBOL` defaults to `ETH/USD`; set it explicitly because code defaults differ by service.
- The legacy `RULES_OVERRIDE_SELL` spelling is accepted as a fallback; prefer `RULE_OVERRIDE_SELL`.
- `ALPACA_PAPER` is descriptive only: the trading clients are hardcoded to paper mode.
- A prior local account smoke-check file contained embedded credentials. It now reads credentials from environment variables only. Rotate any credentials that may have been real or exposed in repository history.
- The tracked local `.env` was removed from the Git index; the working copy was preserved and `.env` is ignored. Removing a file does not erase prior Git history, so rotate any real credentials that were ever committed.

## Documentation and submission package

- [Automated Trading Bot Word guide](./docs/automated_trading_bot.docx)
- [Final project report](./docs/final_project_report.md)
- [Validation package and results](./docs/validation/README.md)
- [Updated architecture diagrams](./docs/images/updated_architecture.png), [user workflow](./docs/images/main_user_workflow.png), [connected components](./docs/images/connected_components.png), and [service integrations](./docs/images/data_service_integrations.png)
- [Presentation slide deck](./docs/presentation.pptx) and [speaker notes](./docs/presentation_notes.md)
- [Reproducible demo output](./docs/validation/demo_evidence.json)

## Known gaps

- The demo injects a fixed analysis fixture and decision; it does not run TensorFlow, Redis, Alpaca, Ollama, or external news search.
- There is no held-out model evaluation, walk-forward backtest, prediction calibration, or proof of trading profitability.
- Redis pub/sub is transient; there is no durable trade ledger, fill reconciliation, alerting, or restart recovery.
- Position lookup failures in the Brain are currently treated as no open position, so production hardening is needed before any trading use.
- Health checks, CI/CD and public-cloud deployment are not implemented.
