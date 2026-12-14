# Evaluation Report — Vera Intelligence

All numbers below were directly measured by running the automated test suite, dataset generator, and time-aligned evaluation harness in this repository.

## 1. Automated Test Suite (`pytest -v`)

- **Result**: **15 / 15 passed** (`0.82s`)
- **Test Modules**:
  - [tests/test_api_contracts.py](../tests/test_api_contracts.py) (4 tests): `/v1/healthz` empty warmup invariant, `/v1/metadata` schema, `/v1/context` versioning/409 idempotency/400 invalid scope/413 500KB limit, `/v1/tick` & `/v1/reply` schemas, `/v1/teardown`, `compose()` contract, and `/api/lab/*` isolation.
  - [tests/test_intelligence.py](../tests/test_intelligence.py) (5 tests): All 5 verticals & evidence provenance, hidden context injection & analytics cache invalidation, customer consent & cross-merchant isolation, hallucination firewall / duplicate / expiry suppression, data quality & prompt injection.
  - [tests/test_conversations.py](../tests/test_conversations.py) (4 tests): EN & Hinglish auto-reply detection, intent-to-action transition & multi-turn memory, hostile/STOP/GST curveball/prompt injection handling, and `conversation_handlers.respond()`.
  - [tests/test_concurrency_and_fallback.py](../tests/test_concurrency_and_fallback.py) (2 tests): LLM timeout circuit breaker + deterministic fallback, and concurrent `POST /v1/context` threads.

## 2. Time-Aligned Lifecycle Evaluation (`scripts/run_time_aligned_eval.py`)

Because the seed dataset timestamps are anchored around `2026-04-26`, the time-aligned harness evaluates `/v1/tick` at `2026-04-26T10:35:00Z` without weakening production expiry enforcement.

- **Warmup Contexts Loaded**: `category: 5`, `merchant: 50`, `customer: 200`, `trigger: 0`
- **Triggers Evaluated**: `100` (across 10-trigger tick batches)
- **Proactive Actions Emitted**: `61` (eligible after consent, deduplication, fatigue, and per-merchant tick caps)
- **Average `/v1/tick` Latency**: `9.95 ms` (30,000 ms official limit)
- **Average `/v1/reply` Latency**: `4.43 ms` (30,000 ms official limit)
- **Adaptive Context Injection**: Passed (category `v2` unseen digest `DCI Advisory May 2026` cited immediately in next tick)
- **Replay Scenarios**: Passed `auto_reply_hell`, `intent_transition`, and `hostile_and_curveball`

## 3. Baseline vs Vera Intelligence (30 Canonical Test Pairs)

Evaluated across all 30 canonical pairs in `dataset/expanded/test_pairs.json` using Vera's internal pre-flight quality gate (`vera/validator.py`). Note: these are **internal pre-flight quality metrics**, not official external judge LLM scores.

| Dimension / Metric | Naive Single-Prompt Baseline | Vera Intelligence |
|---|---|---|
| Specificity (0–10) | `5.10` | **`9.00`** |
| Category Fit (0–10) | `5.13` | **`9.33`** |
| Merchant Fit (0–10) | `7.87` | **`9.53`** |
| Trigger Relevance (0–10) | `8.10` | **`8.27`** |
| Engagement Compulsion (0–10) | `5.20` | **`8.83`** |
| Avg Quality/Firewall Violations | `2.70` | **`0.00`** |

## 4. Known Limitations

- **Official `judge_simulator.py` LLM Run**: Local environment has no external `LLM_API_KEY` set, so the external LLM-as-a-judge scoring run in `judge_simulator.py` was not executed against OpenAI/Anthropic/Gemini; all HTTP endpoint behaviors and replay flows were verified locally via `pytest` and `run_time_aligned_eval.py`.
- **Browser Automation Check**: Headless Chrome DevTools (`DevToolsActivePort`) was unavailable on the local machine during verification; the built React SPA (`frontend/dist`) and all `/api/lab/*` backend routes were verified directly against the running `uvicorn` server.
- **Storage Persistence**: State lives in-memory with thread locks (matching the challenge spec for single-worker stateless restarts); multi-worker horizontal scaling would require backing `ContextStore` with Redis/Postgres.
