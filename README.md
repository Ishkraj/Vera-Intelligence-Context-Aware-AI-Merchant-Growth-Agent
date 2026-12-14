# Vera Intelligence
### Context-Aware Merchant Growth Agent

"Not just a chatbot. An intelligent merchant growth engine."

Built for the **magicpin AI Challenge** — combining deterministic business intelligence, 4-layer evidence grounding, anti-hallucination verification, and conversational action generation across all five local-commerce verticals (`dentists`, `salons`, `restaurants`, `gyms`, `pharmacies`).

---

## What Makes Vera Intelligence Different

| Unique Feature | Innovation & Business Value |
| --- | --- |
| Hybrid AI Engine | Combines deterministic reasoning with LLM intelligence |
| Evidence Grounding | Uses actual merchant data instead of generic assumptions |
| Anti-Hallucination Firewall | Validates business facts before sending responses |
| Instant Auto-Reply Detection | Eliminates unnecessary automated conversation turns |
| Intent-to-Action Engine | Converts merchant acceptance into useful deliverables |
| Adaptive Context Intelligence | Responds immediately to unseen and updated context |
| Business Opportunity Engine | Converts merchant metrics into actionable recommendations |
| Explainable AI | Makes decisions and supporting evidence inspectable |
| Intelligent Fallback | Remains operational during LLM provider failures |
| Interactive Evaluation Lab | Demonstrates actual AI capabilities and reliability |

---

## Architecture at a Glance

```text
Context Store (atomic, versioned, isolated /v1 vs /api/lab)
  -> Data Quality & Consent Guard
  -> 4-Layer Evidence Engine (Category + Merchant + Trigger + Customer)
  -> Business Analytics & Opportunity Simulator
  -> Smart Trigger Ranker (urgency, fatigue, expiry, dedup)
  -> Next Best Action & Strategy Router
  -> Hybrid Composer (LLM @ temp=0 OR Context-Aware Deterministic Engine)
  -> Anti-Hallucination Firewall & Quality Gate -> Action Draft Ledger
```

- **Backend**: Python 3.13, FastAPI, Pydantic v2 (`bot.py`, `conversation_handlers.py`, `vera/*`).
- **Frontend**: React 18, Vite, Tailwind CSS, Lucide Icons (`frontend/`) styled with magicpin's palette (`#4217BC`, `#281080`, `#ED1479`, `#F2ECFF`).

---

## Measured Testing & Evaluation Results

- **Automated Test Suite (`pytest -v`)**: **15 / 15 passed** in `0.82s` (API schemas, versioning/idempotency, 500 KB cap, hidden context injection, consent isolation, auto-reply EN/Hinglish, intent transition, prompt injection, concurrency, circuit-breaker fallback).
- **Time-Aligned Lifecycle Harness (`scripts/run_time_aligned_eval.py`)**:
  - **Warmup**: `5` categories, `50` merchants, `200` customers, `100` triggers loaded cleanly.
  - **Measured Latency**: `9.95 ms` avg `/v1/tick`, `4.43 ms` avg `/v1/reply` (vs 30,000 ms budget).
  - **Adaptive Injection & Replays**: Passed unseen digest injection, auto-reply hell (3x), immediate intent transition, and hostile/GST curveball replays.
- **Canonical Submission (`submission.jsonl`)**: Generated for all **30 / 30** pairs via `bot.compose()`.
- **Baseline vs Vera (Internal Pre-Flight Gate, 30 pairs)**:
  - Specificity: `5.10` -> **`9.00`** | Category Fit: `5.13` -> **`9.33`** | Merchant Fit: `7.87` -> **`9.53`** | Engagement: `5.20` -> **`8.83`** | Firewall Violations: `2.70` -> **`0.00`**.
- **Official LLM Judge Simulator**: Not run against external provider yet (no `LLM_API_KEY` configured in local environment; run `judge_simulator.py` after setting `LLM_API_KEY`).

---

## Quick Start

```bash
pip install -r requirements.txt
python dataset/generate_dataset.py --seed-dir dataset --out dataset/expanded
python scripts/generate_submission.py
uvicorn bot:app --host 0.0.0.0 --port 8080
```

Open `http://localhost:8080` for the interactive Playground & Evaluation Lab. Official endpoints run at `/v1/context`, `/v1/tick`, `/v1/reply`, `/v1/healthz`, `/v1/metadata`, and `/v1/teardown`.

---

## Trade-offs & Additional Context Needed

- **Trade-offs**: Deterministic business math and grounded fallback templates prioritize zero-hallucination reliability and sub-15ms latency over open-ended LLM creativity when no API key is attached.
- **High-value additional context**: Real merchant booking calendar availability, per-SKU/service profit margins, historical WhatsApp send-time open rates, and verified customer CRM consent timestamps would sharpen slot-filling and ROI estimation.

---

## Detailed Documentation

- [System Architecture](docs/ARCHITECTURE.md)
- [Implemented Feature Details](docs/FEATURE_DETAILS.md)
- [Evaluation & Benchmark Report](docs/EVALUATION_REPORT.md)
- [API Request/Response Examples](docs/API_EXAMPLES.md)
- [Deployment & Operations Guide](docs/DEPLOYMENT.md)
