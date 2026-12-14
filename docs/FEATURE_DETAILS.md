# Feature Details — Vera Intelligence

This document maps each implemented capability in Vera Intelligence to its module and exact behavior.

## 1. Hybrid AI Decision Engine (`vera/composer.py`, `vera/llm_client.py`)
- Numerical calculations (CTR gaps, peer deltas, opportunity simulations), consent checks, trigger eligibility, suppression, and state transitions execute deterministically in Python.
- When an LLM provider key (`OPENAI`, `ANTHROPIC`, `GEMINI`, `DEEPSEEK`, `GROQ`, `OPENROUTER`, or `OLLAMA`) is configured, the LLM refines natural phrasing at `temperature=0.0` using only extracted evidence items and category voice constraints.
- Every LLM response must pass the Anti-Hallucination Firewall (`vera/validator.py`); if it fails or the provider errors/times out, Vera seamlessly falls back to the deterministic grounded composition.

## 2. 4-Layer Evidence Grounding (`vera/evidence_engine.py`)
- Extracts structured `EvidenceItem` records from Category (`peer_stats`, `digest`, `trend_signals`), Merchant (`identity`, `performance`, `offers`, `customer_aggregate`, `subscription`, `review_themes`), Trigger (`payload`), and Customer (`identity`, `relationship`, `preferences`).
- Tracks `field_path`, `context_version`, numeric tokens, and `source_citation` (e.g., `JIDA Oct 2026, p.14`, `DCI circular 2026-11-04`).

## 3. Anti-Hallucination Firewall & Quality Gate (`vera/validator.py`)
- **Zero URLs**: Rejects `http://`, `https://`, `www.` in WhatsApp bodies (preventing Meta template rejection penalties).
- **Numeric Whitelist**: Extracts every number/percentage/rupee figure from all 4 contexts and flags any ungrounded number in LLM outputs.
- **Category Taboo Enforcement**: Rejects any phrase in `category.voice.vocab_taboo` (e.g., `"guaranteed"`, `"100% safe"`, `"miracle"`).
- **Customer Leakage Guard**: Blocks internal merchant metrics from appearing in `merchant_on_behalf` messages.
- **Anti-Pattern Checks**: Flags generic preambles, competing multi-CTAs, generic `% off` discounts when `service_at_price` offers exist, and verbatim repetition within a conversation.

## 4. Instant Auto-Reply Detection (`vera/auto_reply.py`)
- Detects canned WhatsApp Business auto-replies in English, Hindi, and Hinglish (e.g., `"Thank you for contacting..."`, `"Our team will respond shortly"`, `"Aapki jaankari ke liye... shukriya"`, `"main ek automated assistant"`).
- Fingerprints normalized messages across both `conversation_id` and `merchant_id` rolling history:
  - Occurrence 1: Sends 1 polite flag for the owner (`action="send"`).
  - Occurrence 2: Backs off 24 hours (`action="wait"`, `wait_seconds=86400`).
  - Occurrence 3+: Closes cleanly (`action="end"`).

## 5. Intent-to-Action & Deliverable Generation (`vera/intent_router.py`, `vera/action_generator.py`)
- Classifies `explicit_accept`, `slot_selection`, `modify_request`, `wait_postpone`, `stop_opt_out`, `hostile`, `out_of_scope`, `prompt_injection`, `question`, and `ambiguous`.
- When a merchant accepts (`"Ok lets do it. Whats next?"`, `"Yes, draft it"`), Vera **immediately generates a concrete deliverable** (`campaign_draft`, `gbp_post`, `review_response`, `customer_retention`, `appointment_reminder`, `research_summary`, `profile_plan`, or `onboarding_checklist`) and logs it in the Action Draft Ledger with `status="awaiting_approval"` — clearly distinguishing draft creation from external publishing.

## 6. Adaptive Context & Engagement Fatigue (`vera/context_store.py`, `vera/trigger_ranker.py`)
- Filters expired triggers against simulated `now`, duplicate `suppression_key`s, opted-out merchants/customers, rejected topics, and `3+` unreplied-nudge fatigue streaks.
- Re-computes analytics and invalidates stale caches automatically whenever a context version increments.

## 7. Security & Adversarial Protection (`vera/security.py`)
- Neutralizes prompt injection (`"Ignore previous instructions..."`) and cross-merchant data probes (`"reveal another merchant's data"`) without crashing or leaking state.
- Handles off-topic curveballs (`"help me file my GST"`) politely and redirects back to the merchant's active growth workflow.
