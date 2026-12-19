# x23 Automated Trading Bot — Final Project Report

**Project:** x23  
**System:** Crypto-market analysis and Alpaca paper trading  
**Submission scope:** Working offline feature slice, integrated service source/configuration, reproducible tests, technical documentation and presentation materials  
**Evidence status:** Offline feature tests pass; external service integration and model quality are not verified in this environment.

## 1. Problem and goals

The project explores how to combine a live crypto-quote feed, technical analysis, a time-series machine-learning score, an LLM recommendation, deterministic safety gates and paper-order sizing in a modular system. The central engineering goal is a traceable workflow from a market quote to a gated trade signal and simulated or paper order.

The reproducible prototype focuses on the highest-risk deterministic decision and order-sizing boundary. The same pure Python helpers are used in service code and by the offline demo, allowing the decision path to be tested without provider credentials or network calls.

## 2. Implemented features and requirement status

| Requirement | Status | Evidence / notes |
|---|---|---|
| Functional completeness | **Partial** | Four service modules and Redis workflow are configured. Offline feature slice runs quote fixture → strategy gate → validated signal → simulated sizing. Provider-backed runtime was not exercised end-to-end. |
| Algorithmic complexity | **Documented** | Feature calculations, Transformer attention, rule gates and sizing complexity are described below and in the Word guide. |
| System design and architecture | **Implemented / documented** | Ingestor, Analyst, Brain, Executor and Redis boundaries; shared contracts and container build contexts are documented. |
| Code quality and documentation | **Improved** | Core deterministic logic is isolated in reusable modules, missing-analysis and invalid-signal paths fail closed, credentials were removed from the legacy smoke check, and setup/limitations are documented. |
| Appropriate technology choices | **Implemented / justified** | Python, Redis, Alpaca SDK, TensorFlow/Keras, Ollama and Docker Compose are used for their respective roles; see technology choices. |
| Innovation and creativity | **Demonstrated, modest scope** | Hybrid Transformer score + LLM recommendation + deterministic policy gate is a thoughtful ensemble pattern; it is not claimed to be a novel model or proven better than alternatives. |
| Testing and validation | **Partial but reproducible** | 13 dependency-free unit/feature integration tests pass; a 10,000-iteration in-process microbenchmark and deterministic JSON demo are included. External API and container runtime validation remain gaps. |
| Presentation and reporting | **Implemented** | This report, updated Word technical guide, slide deck, speaker notes and JSON demo evidence are included. |
| Containerization bonus | **Images built and import-smoke-tested; full runtime pending** | Compose configuration validated; all four service images built, and each service module plus shared helpers imported in its image. The connected multi-service runtime was not started. |
| CI/CD bonus | **Not implemented** | No automated CI workflow is included. |
| Public cloud bonus | **Not implemented** | No AWS, Azure or GCP deployment is included. |

## 3. Features and algorithms

### Main workflow

1. The Ingestor publishes Alpaca crypto quotes to Redis `market_ticks`.
2. The Analyst requests historical minute bars, builds returns, normalized RSI, EMA spread and volume-change features, calculates EMA/MACD/RSI/Fibonacci indicators, and runs its Transformer model. It stores analysis in Redis.
3. The Brain combines the analysis with current position information, optional news and an Ollama JSON recommendation.
4. A deterministic policy gate checks position, trend, Fibonacci zone, momentum, model threshold and exit conditions. Only `BUY` and `SELL` are published.
5. The Executor validates the signal, checks buy/sell sizing and minimum notional, and submits a paper market order.

### Machine-learning model

The Analyst implements a binary directional Transformer encoder. Its sequence comprises four engineered features over a configurable lookback (default 30 minute-bars). Two self-attention encoder blocks feed a global-average pool, a 32-unit dense layer and a sigmoid score. Training labels represent whether the close five bars ahead is higher than the current close; binary cross-entropy and Adam are used. Defaults include three days of minute bars, 20 epochs, batch size 32, learning rate 0.0001 and a daily retraining interval.

Self-attention is appropriate as an experiment for ordered multivariate sequences because it can combine information from different positions in the lookback window. The model score is only an additional rule input; it is not the sole decision-maker. There is no evidence in this repository that the Transformer outperforms a simpler baseline, and its score is not calibrated as a real-world probability.

### Complexity and efficiency

Let `N` be the number of input bars, `L` the sequence length, `d` the embedding width and `E` the number of training epochs.

| Operation | Approximate cost | Reasoning |
|---|---|---|
| Technical indicators | `O(N)` time; `O(N)` retained tabular data | EMA/RSI/MACD and feature arrays are evaluated over the bars; pandas retains columns for downstream windows. |
| One Transformer attention block | `O(L²d + Ld²)` compute and `O(L²)` attention-map memory, excluding batch multiplier | Self-attention compares positions pairwise; projection/feed-forward costs depend on `d`. The configured `L=30` bounds inference cost for this prototype. |
| Transformer training | Approximately `O(E · S · (L²d + Ld²))`, where `S` is the number of training windows | Each epoch processes the generated sequence windows; actual runtime depends on TensorFlow, batch size and hardware. |
| Rule gate | `O(1)` time and `O(1)` extra space for the fixed set of features | A constant number of scalar comparisons and mapping lookups are performed per quote. |
| Order sizing and signal validation | `O(1)` time and `O(1)` space | Fixed scalar validation, caps and arithmetic. |
| Redis pub/sub | Proportional to serialized message size and subscriber fan-out | Lightweight event handoff, but messages are transient rather than durable. |

### Data structures

Market and signal payloads are JSON objects; Redis pub/sub transports events; the Analyst uses pandas/NumPy arrays and tables for features/windows; shared Pydantic declarations document contracts; the offline demo returns structured dictionaries and writes JSON evidence.

## 4. System design and technology choices

- **Python:** one language across service logic, model training/inference and tests.
- **Redis:** simple low-latency pub/sub and ephemeral analysis handoff. The trade-off is no durable event history or replay.
- **Alpaca SDK:** crypto market-data access and paper-account/order integration.
- **TensorFlow/Keras:** integrated Transformer model construction, training and inference; CPU mode is configured for the Analyst.
- **Ollama:** local language-model generation through a host endpoint, avoiding an external hosted LLM API in the configured topology.
- **Docker Compose:** local multi-service orchestration with Redis and independent service images. Builds now use the repository root context so each service can import shared policy/sizing code.
- **Standard-library test/demo core:** deterministic strategy and sizing tests do not require network services, secrets, TensorFlow or Alpaca packages.

The design separates quote ingestion, analysis, policy decisions and order execution. `shared/strategy.py` and `shared/execution.py` are the tested policy seams. The demo supplies fixed upstream fixtures to validate the downstream feature path reproducibly.

## 5. Validation outcomes

### Test strategy

- Unit tests cover buy eligibility, duplicate-position protection, missing-analysis behavior, stop-loss precedence, sell override, amount limits, minimum notional, invalid prices and signal-schema rejection.
- The end-to-end offline feature-slice test executes the quote/analysis fixture through the real strategy helper, validates the signal, then calculates a simulated order using the real sizing helper.
- `compileall` checks syntax for the changed service and helper code.
- A standard-library benchmark measures only the local policy and sizing functions; it excludes model inference, Redis, Alpaca and Ollama.

### Results recorded in this workspace

- **13 tests passed** using `python -m unittest discover -s tests -v`.
- **Syntax compilation passed** for `shared`, `services`, `demo.py` and `tests`.
- **Benchmark (2026-12-19, Windows 11 / CPython 3.14.5):** 10,000 decision-plus-sizing iterations; mean 0.009873 ms, median 0.008200 ms, p95 0.012900 ms in the recorded run. These figures are a microbenchmark, not a production latency claim; see `docs/validation/benchmark_results.json`.
- **Demo:** deterministic fixture produces `BUY` with `buy_conditions_confirmed`; $1,000 simulated cash at 10% sizing estimates $100 notional and 0.0396 ETH at the fixture price. No external API or order is called. See `docs/validation/demo_evidence.json`.
- **Container build:** `docker compose config --quiet` passed; `docker compose build` built all four images. Each image successfully imported its service module and shared policy/sizing modules in a no-credentials container smoke check.
- **External integration:** Alpaca, Redis and Ollama workflow was not exercised in this validation; paper credentials and external service readiness were not used as test dependencies.

### Diagrams

The updated documentation includes a conceptual [main user workflow](images/main_user_workflow.png), [connected-components view](images/connected_components.png), [data/service integrations diagram](images/data_service_integrations.png), and [updated system architecture](images/updated_architecture.png). The workflow describes one quote cycle; the Analyst and Brain independently subscribe to `market_ticks`.

![Updated x23 system architecture](images/updated_architecture.png)

### Defects found and addressed

1. Missing analysis could bypass the rule gate and leave the Brain attempting to log a missing indicator object. The gate now returns `HOLD` with an `analysis_unavailable` reason.
2. The Executor treated any non-`BUY` action as `SELL`. It now accepts only `BUY` or `SELL` and validates a non-empty symbol and finite positive price before sizing.
3. The environment template used a plural sell-override name while the Brain read only a singular form. Both spellings now work; the singular form is documented as preferred.
4. Service Docker build contexts excluded the repository-level `shared` package. Compose now builds from the repository root and service images copy their own sources plus shared modules.
5. The legacy account smoke-check contained embedded credential literals. It now requires environment variables. The local `.env` is ignored and removed from the Git index while the developer's local file is preserved. Git history is not rewritten; rotate any credentials that were real.

## 6. Limitations, remaining defects and next steps

- The demo uses a fixed feature fixture and preselected model/LLM action; it does not validate real market-data feature computation or the neural model.
- No historical holdout evaluation, walk-forward validation, backtest, transaction-cost model, calibration, or profitability result is provided.
- `TradingBrain.get_position_details` currently converts API errors into an empty-position result. For production safety, position lookup failure should be distinguishable from a confirmed empty position and should block new buys.
- Redis pub/sub has no persistence/replay; orders are not reconciled against fills and no audit ledger or alerting exists.
- Compose has no health/readiness checks. External service availability, rate limits, credentials and Ollama model provisioning remain operator responsibilities.
- All four images build and their modules import, but the complete multi-service stack was not started. Run `docker compose up --build`, then verify Redis service connectivity and paper-account behavior in a dedicated test environment.
- Before any deployment beyond paper mode: add integration tests with controlled provider mocks, durable order state, idempotency, explicit position lookup failures, risk limits, security review, monitoring, CI and a reviewed secret-management process.

## 7. Running the submission

From `x23/`, run the dependency-free demo and tests using the commands in `README.md`. To use the multi-container path, copy `.env.example` to a private `.env`, supply paper-account credentials, ensure Ollama is reachable, and then run Docker Compose. Never share `.env` or use live-account credentials with this prototype.
