# Presentation Notes — x23 Automated Trading Bot

Use the accompanying `presentation.pptx` as an 8–10 minute project presentation.

1. **Problem and objective (1 min):** Explain why crypto quotes, analysis, AI opinions and order management need clear boundaries and guardrails.
2. **System architecture (1 min):** Walk from Alpaca quote stream through Redis, Analyst, Brain and Executor. Emphasize paper-only trading.
3. **Algorithms (1.5 min):** Describe the four engineered features, 30-step Transformer sequence, sigmoid score and deterministic rule gate. State that model superiority has not been evaluated.
4. **Feature demonstration (1 min):** Run `python demo.py` from `x23/`. Point out the fixed fixture, approved BUY gate and simulated order; no provider call occurs.
5. **Validation (1 min):** Run `python -m unittest discover -s tests -v`; report 13 passing tests and describe edge/failure cases.
6. **Performance (30 sec):** Report the 10k-operation local microbenchmark with the explicit caveat that network, model and container costs are excluded.
7. **Technology and design (1 min):** Explain Python, Redis, Alpaca SDK, TensorFlow, Ollama and Docker Compose choices and trade-offs. Note that all four container images built and passed module-import smoke tests, while the connected stack was not started.
8. **Limitations and roadmap (1 min):** Cover absent external end-to-end validation, unvalidated model quality, transient Redis, position-lookup failure handling, and future durable audit, integration tests, CI/CD and cloud options.

The demo output and validation methodology are in `docs/validation/README.md` and `docs/validation/demo_evidence.json`.
