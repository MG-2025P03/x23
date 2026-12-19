# Validation Package

This package records the current test strategy and results for the x23 implementation. It includes test output, benchmark output, syntax-check evidence, demo output, and diagrams for the user workflow, connected services, integrations, and updated architecture.

## Reproduce the checks

Run from the `x23` directory with Python 3.12+:

```powershell
python -m unittest discover -s tests -v
python demo.py
python demo.py --output docs\validation\demo_evidence.json
python -m tests.benchmark_feature_slice
python -m compileall -q shared services demo.py tests
docker compose config --quiet
```

The unit tests, demo, benchmark, and syntax check use the Python standard library and local `shared/` modules; they need no credentials, Redis, Alpaca, Ollama, TensorFlow, or third-party search provider. Docker checks need Docker Desktop and images as noted below.

The offline integration demo feeds a fixed synthetic quote, fixed indicators/model score, and a simulated decision into the actual `shared.strategy` and `shared.execution` functions used by the Brain and Executor. It writes a JSON order estimate marked `SIMULATED`; it never contacts a broker or places an order.

## Test strategy

Validation is layered around the highest-risk deterministic seam:

1. **Strategy unit tests** isolate the decision gate and check allowed/blocked actions, precedence, and missing state.
2. **Execution unit tests** isolate amount calculation, minimum-notional decisions, and trade-signal validation before any broker client call.
3. **Offline feature integration test** connects the quote/analysis fixture to the shared decision logic, executable signal, and sizing helper. This is a local component-level integration, not the live distributed service integration.
4. **Syntax validation** compiles service/helper/demo/test Python files without importing optional provider/model packages.
5. **Microbenchmark** samples the strategy gate plus buy sizing 10,000 times in one process. It is an algorithmic microbenchmark, not an end-to-end latency test.
6. **Container validation** checks Compose syntax, built images, and that service modules/shared helpers import in each image. It does not start the connected service stack.

## Unit and feature-slice test results

Captured **2026-12-19 12:26:35 +01:00** on Windows 11, CPython 3.14.5. Command:

```text
python -m unittest discover -s tests -v
Ran 13 tests
OK
```

The full captured runner output, including each test name and runtime, is in [`test_results.txt`](./test_results.txt).

| Test | Expected/observed result |
|---|---|
| `StrategyTests.test_bullish_buy_passes_all_guards` | BUY approved when trend, Fibonacci zone, momentum, and model threshold all pass. |
| `StrategyTests.test_buy_fails_closed_when_analysis_is_missing` | HOLD with missing analysis. |
| `StrategyTests.test_position_check_blocks_duplicate_buy` | HOLD when a position is already open and position checks are enabled. |
| `StrategyTests.test_stop_loss_overrides_model_hold` | SELL at the configured loss boundary, even when the model decision is HOLD. |
| `StrategyTests.test_sell_without_position_is_held` | HOLD when there is no position profit context. |
| `StrategyTests.test_sell_override_blocks_weak_sell` | HOLD when neither profit nor the override's bearish/support-break condition allows the sell. |
| `StrategyTests.test_disabled_rules_preserve_model_decision` | With the global gate disabled, preserve the input action. |
| `ExecutionTests.test_buy_size_respects_cash_buffer` | Buy notional is capped at 95% of available funds; quantity is calculated at the supplied price. |
| `ExecutionTests.test_buy_size_skips_below_minimum` | No size for zero buying power or calculated notional below the minimum. |
| `ExecutionTests.test_buy_size_rejects_non_positive_price` | Raises `ValueError` for a zero price. |
| `ExecutionTests.test_sell_quantity_checks_position_and_minimum` | No quantity for missing/under-minimum position; returns the position quantity when eligible. |
| `ExecutionTests.test_signal_validation_rejects_invalid_action_and_price` | Rejects HOLD as an executable action and rejects NaN price. |
| `ExecutionTests.test_end_to_end_offline_feature_slice` | Fixture yields approved BUY, valid signal, positive simulated quantity, and explicitly no broker submission. |

These are deterministic tests of the extracted policy and sizing helpers. They do not prove that Alpaca accepts the order, that a quote/analysis pair is fresh, or that a position lookup is reliable.

## Integration, syntax, and container results

### Offline integration

`demo.py` runs a fixed ETH/USD quote through the same shared strategy gate used by the Brain, validates the resulting BUY signal, and calculates a simulated order using the Executor's shared sizing function. In the captured fixture it returns:

- Rule decision: `BUY`, reason `buy_conditions_confirmed`.
- Simulated available cash: `$1,000`; configured demo fraction: `10%`.
- Estimated notional: `$100`; estimated quantity: `0.0396 ETH` at the fixture bid.
- Execution status: `SIMULATED - not submitted to Alpaca`.

The exact output is in [`demo_evidence.json`](./demo_evidence.json). This is a component-level integration test and demonstration; it stubs the upstream data, analysis, and model/LLM decisions.

### Syntax

`python -m compileall -q shared services demo.py tests` completed with exit code 0. The evidence is in [`syntax_check.txt`](./syntax_check.txt). This catches syntax/bytecode compilation failures but is not a dependency-complete runtime import test.

### Docker

`docker compose config --quiet` passed. The four images (`x23-ingestor`, `x23-analyst`, `x23-brain`, and `x23-executor`) were built, and a no-credentials container smoke check imported each image's service module and shared helper modules. See [`container_results.txt`](./container_results.txt) for commands and outcomes.

The Compose stack was **not started** as a connected runtime test. Image build/import does not test Redis message delivery, external provider connectivity, credentials, LLM responses, or paper-order acceptance.

## Performance measurement

`python -m tests.benchmark_feature_slice` ran 10,000 iterations. In the captured run:

| Metric | Result |
|---|---:|
| Mean | 0.009873 ms / iteration |
| Median | 0.008200 ms / iteration |
| p95 | 0.012900 ms / iteration |

Full machine/runtime metadata and the measurement scope are saved in [`benchmark_results.json`](./benchmark_results.json). The measured operation is only rule evaluation plus pure buy sizing, timed with `perf_counter_ns()` in one local Windows 11 / CPython 3.14.5 process. The run is not an isolated benchmark and should be treated as an indicative local microbenchmark. It excludes TensorFlow inference/training, serialization, Redis, Alpaca, Ollama, news search, Docker/network latency, and order fill time. No throughput or production latency claim follows from these numbers.

## Edge cases and failure behavior exercised

- Missing analysis blocks a trade and returns HOLD.
- Existing position blocks a duplicate buy if the position guard is active.
- Stop-loss threshold takes precedence over a non-selling model decision.
- Sell recommendation without an open position stays HOLD.
- Sell override blocks a weak sell when profit/bearish/support-break conditions are not met.
- Global rules disabled preserves the supplied decision.
- Zero available cash, below-minimum buy notional, missing position, under-minimum sell value, and non-positive price do not produce an executable order size.
- An unsupported HOLD action and NaN price are rejected by the signal parser.

The current tests do not cover malformed Redis JSON through a running subscriber, API timeouts, stale analysis, concurrent signals, duplicate order delivery, price slippage, provider rate limits, Redis disconnect/reconnect, or partial fills. These are known integration/operational gaps, not passing test cases.

## Defects found and resolved

1. **Missing-analysis handling:** the earlier Brain path could continue with no usable indicator object. The shared policy now returns HOLD with `analysis_unavailable`, and the Brain initializes missing analysis as an empty mapping.
2. **Unsafe action fall-through:** Executor previously treated every non-BUY value as SELL. It now accepts only BUY/SELL and parses required symbol/action/finite-positive price before order placement.
3. **Signal and amount boundary checks:** shared helpers validate finite numeric inputs, positive price, nonnegative settings, available funds, minimum notional, and open sell quantity.
4. **Configuration spelling:** Brain accepts `RULE_OVERRIDE_SELL` and the existing plural alias `RULES_OVERRIDE_SELL`.
5. **Container import boundary:** service Dockerfiles now copy their own sources plus the repository `shared/` package, and Compose uses the repository root build context.
6. **Credential hygiene:** embedded credentials were removed from the account smoke-check; the tracked local `.env` was removed from the index, ignored, and preserved locally. Git history was not rewritten; rotate any credentials that were real.

## Limitations and next validation steps

- **No live end-to-end test:** do not infer working provider connectivity or end-to-end trading from offline tests or successful image builds. Add mocked integration tests and a paper-account smoke test in a credential-controlled environment.
- **Unknown position state:** `TradingBrain.get_position_details` currently converts API errors into an empty position. Harden it to distinguish “unknown” from “no position” and block buys if the account state is unavailable.
- **No model-quality result:** there is no held-out set, walk-forward validation, calibration, baseline comparison, transaction-cost-aware backtest, or profitability result.
- **Transient messaging:** Redis pub/sub has no persistence/replay. Add durable order intent/history, idempotency, fill reconciliation, and restart/recovery behavior.
- **No operational readiness/monitoring:** Compose has no health checks, alerts, or service readiness gate; provider timeouts and rate limits need explicit handling.
- **Benchmark scope:** repeat in a controlled environment and add full-pipeline latency/load tests before making performance claims.
- **No CI/CD or cloud deployment:** these extra-credit items are not implemented or claimed.

## Diagram package

### Main user workflow

![Main user workflow](../images/main_user_workflow.png)

This is a conceptual per-quote view. The Analyst and Brain independently subscribe to `market_ticks`; they are not orchestrated as a synchronous request chain. The repository has no interactive trading UI.

### Connected components

![Connected components](../images/connected_components.png)

The figure shows Compose services, Redis contracts, and the shared helper modules.

### Data and service integrations

![Data and service integrations](../images/data_service_integrations.png)

The lanes show Alpaca, Ollama, DDGS and Redis channels/keys, including the direction of requests and orders.

### Updated system architecture

![Updated system architecture](../images/updated_architecture.png)

This view shows the Docker Compose boundary, shared-code build context and external-service boundary.
