# Architecture — Vera Intelligence

Vera Intelligence separates **deterministic business reasoning** from **natural language generation** so every metric, offer, citation, consent decision, and state transition is auditable, concurrency-safe, and immune to LLM hallucinations or outages.

## End-to-End Pipeline

```mermaid
flowchart LR
    A["Context Store\n(vera/context_store.py)"] --> B["Data Quality & Consent\n(data_quality.py / consent_guard.py)"]
    B --> C["Evidence Engine\n(evidence_engine.py)"]
    C --> D["Business Analytics\n(analytics.py)"]
    D --> E["Trigger Ranker\n(trigger_ranker.py)"]
    E --> F["Next Best Action\n(next_best_action.py)"]
    F --> G["Hybrid Composer\n(composer.py + llm_client.py)"]
    G --> H["Anti-Hallucination Firewall\n& Quality Gate (validator.py)"]
    H --> I["Action Draft Ledger\n(action_generator.py)"]
```

## State Isolation Design

| Surface | Store Instance | Initial State | Purpose |
|---|---|---|---|
| Official Judge API (`/v1/*`) | `official_store` in [bot.py](../bot.py) | Empty (`0` contexts) | Strictly satisfies judge warmup (`GET /v1/healthz` starts at 0) and mid-test incremental context pushes |
| Frontend Demo & Labs (`/api/lab/*`) | `_demo_store` in [vera/lab_api.py](../vera/lab_api.py) | Preloaded from `dataset/expanded` | Allows recruiters to explore all 50 merchants, 200 customers, and 100 triggers without ever polluting `/v1/*` |

## Key Engineering Guarantees

1. **Atomic Version Replacement & Cache Invalidation**: `ContextStore.push_context()` acquires an `RLock`, rejects stale or duplicate versions (`cur.version >= version`) with HTTP `409`, deep-copies payloads, and invalidates dependent merchant/category analytics caches immediately.
2. **Thread-Safe Concurrency**: All context reads/writes, suppression ledgers, auto-reply fingerprints, and action drafts are protected by `threading.RLock`.
3. **Sub-15ms Median Latency**: Deterministic scoring, analytics, and fallback composition execute in single-digit milliseconds; LLM calls use bounded timeouts (`12s` default) and a 3-failure circuit breaker so `/v1/tick` and `/v1/reply` stay well inside the `30s` deadline.
4. **Cross-Tenant & Customer Isolation**: `consent_guard.py` enforces `customer.merchant_id == merchant.merchant_id`, non-empty `consent.scope`, and `reminder_opt_in == True`; `validator.py` blocks merchant-internal metrics (`CTR`, `views`, `peer median`, `churn`) from appearing in `merchant_on_behalf` customer messages.
