# API Examples — Vera Intelligence

Base URL (local): `http://localhost:8080`

## 1. `GET /v1/healthz`
```json
{
  "status": "ok",
  "uptime_seconds": 42,
  "contexts_loaded": { "category": 0, "merchant": 0, "customer": 0, "trigger": 0 }
}
```

## 2. `GET /v1/metadata`
```json
{
  "team_name": "Vera Intelligence",
  "team_members": ["Ishkraj Ansari"],
  "model": "vera-hybrid-deterministic-v1",
  "approach": "Hybrid deterministic analytics, 4-layer evidence grounding, anti-hallucination firewall, and context-aware LLM/fallback composer",
  "contact_email": "ishkraj.ansari.ug23@nsut.ac.in",
  "version": "1.0.0",
  "submitted_at": "2026-12-14T15:30:00Z"
}
```

## 3. `POST /v1/context`
Request:
```json
{
  "scope": "category",
  "context_id": "dentists",
  "version": 1,
  "delivered_at": "2026-04-26T09:45:00Z",
  "payload": { "slug": "dentists", "...": "..." }
}
```
Response (`200`):
```json
{ "accepted": true, "ack_id": "ack_dentists_v1", "stored_at": "2026-04-26T09:45:00.123Z" }
```
Re-pushing `version: 1` (`409`):
```json
{ "accepted": false, "reason": "stale_version", "current_version": 1 }
```

## 4. `POST /v1/tick`
Request:
```json
{
  "now": "2026-04-26T10:35:00Z",
  "available_triggers": ["trg_001_research_digest_dentists"]
}
```
Response (`200`):
```json
{
  "actions": [
    {
      "conversation_id": "conv_m_001_drmeera__research_diges_a1b2c3",
      "merchant_id": "m_001_drmeera_dentist_delhi",
      "customer_id": null,
      "send_as": "vera",
      "trigger_id": "trg_001_research_digest_dentists",
      "template_name": "vera_research_digest_v1",
      "template_params": ["Dr. Meera", "Dr. Meera's Dental Clinic", "Lajpat Nagar", "2410", "Dental Cleaning @ ₹299"],
      "body": "Dr. Meera, JIDA Oct 2026, p.14 published a relevant update relevant to your 124 high-risk adult patients: 3-month fluoride varnish recall outperforms 6-month for high-risk adult caries (2,100-patient study) — shows 38% impact. Since your CTR is 2.1% vs 3.0% peer median, sharing patient education builds trust. Want me to send the 2-min summary + draft a patient WhatsApp? — JIDA Oct 2026, p.14",
      "cta": "binary_yes_no",
      "suppression_key": "research:dentists:2026-W17",
      "rationale": "Strategy 'research_authority' for trigger 'research_digest' anchored on Dr. Meera's Dental Clinic metrics (2410 views, 2.1% CTR vs 3.0% peer)."
    }
  ]
}
```

## 5. `POST /v1/reply`
Request:
```json
{
  "conversation_id": "conv_m_001_drmeera__research_diges_a1b2c3",
  "merchant_id": "m_001_drmeera_dentist_delhi",
  "customer_id": null,
  "from_role": "merchant",
  "message": "Ok lets do it. Whats next?",
  "received_at": "2026-04-26T10:42:00Z",
  "turn_number": 2
}
```
Response (`200`):
```json
{
  "action": "send",
  "body": "Done, Dr. Meera! Here is your ready draft for Dr. Meera's Dental Clinic — no extra setup needed:\n\nSummary (JIDA Oct 2026, p.14): ...\n\nNext step: reply CONFIRM to proceed with publishing this draft.",
  "cta": "binary_confirm_cancel",
  "rationale": "Immediate intent-to-action handoff: generated research_summary with zero redundant qualification questions."
}
```

## 6. `POST /v1/teardown`
```json
{ "status": "torn_down", "cleared": true, "previous_counts": { "category": 5, "merchant": 50, "customer": 200, "trigger": 100 } }
```
