"""Frontend Lab & Playground API (/api/lab/*) — strictly isolated from official /v1/* judge state."""

from __future__ import annotations

import copy
import time
import uuid
from typing import Any, Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from vera.action_generator import generate_action_draft
from vera.analytics import analyze_merchant_business
from vera.baseline import compare_baseline_vs_vera
from vera.composer import compose_message
from vera.context_store import ContextStore, utc_now_iso
from vera.conversation_engine import process_reply, process_tick
from vera.dataset_loader import load_dataset_into_store, load_test_pairs
from vera.llm_client import LLMClient
from vera.models import ReplyRequest
from vera.trigger_ranker import score_and_rank_triggers

router = APIRouter(prefix="/api/lab", tags=["Lab"])

_demo_store: Optional[ContextStore] = None
_llm_client = LLMClient()


def get_demo_store() -> ContextStore:
    global _demo_store
    if _demo_store is None:
        _demo_store = ContextStore()
        load_dataset_into_store(_demo_store)
    return _demo_store


class ProactiveLabReq(BaseModel):
    merchant_id: str
    trigger_id: Optional[str] = None
    customer_id: Optional[str] = None
    language_override: Optional[str] = None
    now: str = "2026-04-26T10:35:00Z"


class ReplyLabReq(BaseModel):
    conversation_id: str
    merchant_id: str
    customer_id: Optional[str] = None
    from_role: str = "merchant"
    message: str
    turn_number: int = 2
    received_at: str = "2026-04-26T10:42:00Z"


class DraftActionReq(BaseModel):
    status: str  # approved, rejected, postponed
    note: Optional[str] = None


class GenerateDraftReq(BaseModel):
    draft_type: str
    title: Optional[str] = None


class ContextMutationReq(BaseModel):
    merchant_id: str
    trigger_id: Optional[str] = None
    new_ctr: Optional[float] = None
    new_views: Optional[int] = None
    new_calls: Optional[int] = None
    new_offer: Optional[str] = None
    new_language: Optional[str] = None
    new_digest_title: Optional[str] = None
    new_digest_source: Optional[str] = None
    new_trigger_kind: Optional[str] = None
    customer_id: Optional[str] = None
    withdraw_customer_consent: Optional[bool] = None


@router.get("/overview")
async def lab_overview():
    store = get_demo_store()
    cats = [c["payload"] for c in store.list_contexts("category")]
    merchants = [m["payload"] for m in store.list_contexts("merchant")]
    triggers = [t["payload"] for t in store.list_contexts("trigger")]
    customers = [c["payload"] for c in store.list_contexts("customer")]

    return {
        "counts": store.counts(),
        "llm_mode": _llm_client.active_model_label(),
        "categories": [
            {
                "slug": c["slug"],
                "display_name": c.get("display_name", c["slug"]),
                "tone": c.get("voice", {}).get("tone"),
                "peer_stats": c.get("peer_stats", {}),
                "offer_count": len(c.get("offer_catalog", [])),
                "digest_count": len(c.get("digest", [])),
            }
            for c in sorted(cats, key=lambda x: x["slug"])
        ],
        "merchants": [
            {
                "merchant_id": m["merchant_id"],
                "category_slug": m["category_slug"],
                "name": m["identity"]["name"],
                "owner_first_name": m["identity"].get("owner_first_name", ""),
                "city": m["identity"].get("city", ""),
                "locality": m["identity"].get("locality", ""),
                "languages": m["identity"].get("languages", ["en"]),
                "verified": m["identity"].get("verified", True),
                "ctr": m.get("performance", {}).get("ctr", 0),
                "views": m.get("performance", {}).get("views", 0),
                "calls": m.get("performance", {}).get("calls", 0),
            }
            for m in sorted(merchants, key=lambda x: x["merchant_id"])
        ],
        "triggers": [
            {
                "id": t["id"],
                "kind": t["kind"],
                "scope": t["scope"],
                "source": t["source"],
                "merchant_id": t["merchant_id"],
                "customer_id": t.get("customer_id"),
                "urgency": t.get("urgency", 2),
                "expires_at": t.get("expires_at"),
                "is_placeholder": bool(t.get("payload", {}).get("placeholder", False)),
            }
            for t in triggers
        ],
        "customers": [
            {
                "customer_id": c["customer_id"],
                "merchant_id": c["merchant_id"],
                "name": c["identity"]["name"],
                "state": c["state"],
                "language_pref": c["identity"].get("language_pref", "en"),
                "reminder_opt_in": c.get("preferences", {}).get("reminder_opt_in", True),
                "consent_scope": c.get("consent", {}).get("scope", []),
            }
            for c in customers
        ],
    }


@router.get("/merchant/{merchant_id}")
async def lab_merchant_detail(merchant_id: str):
    store = get_demo_store()
    m_rec = store.get_context("merchant", merchant_id)
    if not m_rec:
        raise HTTPException(status_code=404, detail="Merchant not found")
    merchant = m_rec["payload"]
    cat_slug = merchant.get("category_slug", "")
    c_rec = store.get_context("category", cat_slug)
    category = c_rec["payload"] if c_rec else None

    m_ver = m_rec["version"]
    c_ver = c_rec["version"] if c_rec else 0
    cached = store.get_cached_analytics(merchant_id, m_ver, c_ver)
    if cached is None:
        cached = analyze_merchant_business(category, merchant)
        store.set_cached_analytics(merchant_id, m_ver, c_ver, cached)

    m_triggers = [t["payload"] for t in store.list_contexts("trigger") if t["payload"].get("merchant_id") == merchant_id]
    m_customers = [c["payload"] for c in store.list_contexts("customer") if c["payload"].get("merchant_id") == merchant_id]
    ranked = score_and_rank_triggers(store, "2026-04-26T10:35:00Z", [t["id"] for t in m_triggers])

    return {
        "merchant": merchant,
        "merchant_version": m_ver,
        "category": category,
        "category_version": c_ver,
        "analytics": cached.model_dump(),
        "triggers": m_triggers,
        "ranked_triggers": [r.model_dump() for r in ranked],
        "customers": m_customers,
        "drafts": [d.model_dump() for d in store.get_drafts_for_merchant(merchant_id)],
        "cache_invalidations": store.cache_invalidations_count(),
    }


@router.post("/playground/proactive")
async def lab_playground_proactive(req: ProactiveLabReq):
    store = get_demo_store()
    m_rec = store.get_context("merchant", req.merchant_id)
    if not m_rec:
        raise HTTPException(status_code=404, detail="Merchant not found")
    merchant = m_rec["payload"]
    cat_slug = merchant.get("category_slug", "")
    c_rec = store.get_context("category", cat_slug)
    category = c_rec["payload"] if c_rec else None

    # Resolve trigger
    trigger = None
    t_ver = 1
    if req.trigger_id:
        t_rec = store.get_context("trigger", req.trigger_id)
        if t_rec:
            trigger = t_rec["payload"]
            t_ver = t_rec["version"]
    if trigger is None:
        m_trigs = [t for t in store.list_contexts("trigger") if t["payload"].get("merchant_id") == req.merchant_id]
        if m_trigs:
            trigger = m_trigs[0]["payload"]
            t_ver = m_trigs[0]["version"]
        else:
            trigger = {
                "id": f"trg_adhoc_{req.merchant_id[:12]}",
                "scope": "merchant",
                "kind": "curious_ask_due",
                "source": "internal",
                "merchant_id": req.merchant_id,
                "customer_id": None,
                "payload": {"ask_template": "what_service_in_demand_this_week"},
                "urgency": 2,
                "suppression_key": f"adhoc:{req.merchant_id}",
                "expires_at": "2026-12-31T00:00:00Z",
            }

    cust_id = req.customer_id or trigger.get("customer_id")
    cust_rec = store.get_context("customer", cust_id) if cust_id else None
    customer = cust_rec["payload"] if cust_rec else None

    versions = {
        "category": c_rec["version"] if c_rec else 0,
        "merchant": m_rec["version"],
        "trigger": t_ver,
        "customer": cust_rec["version"] if cust_rec else 0,
    }
    ranked = score_and_rank_triggers(store, req.now, [trigger["id"]]) if store.get_context("trigger", trigger["id"]) else []

    conv_id = f"demo_{req.merchant_id[:12]}_{uuid.uuid4().hex[:6]}"
    composed, trace = compose_message(
        category=category,
        merchant=merchant,
        trigger=trigger,
        customer=customer,
        llm_client=_llm_client,
        versions=versions,
        conversation_id=conv_id,
        override_language=req.language_override,
    )
    if ranked and ranked[0].priority_score:
        trace.priority_score = ranked[0].priority_score

    conv = store.get_or_create_conversation(
        conv_id,
        merchant_id=req.merchant_id,
        customer_id=composed["customer_id"],
        trigger_id=trigger["id"],
        send_as=composed["send_as"],
    )
    conv["preferred_language"] = req.language_override or trace.detected_language
    store.append_turn(conv_id, composed["send_as"], composed["body"], req.now, {"cta": composed["cta"]})
    for d in trace.generated_drafts:
        store.save_draft(d)
    store.add_trace(trace)

    return {
        "action": composed,
        "trace": trace.model_dump(),
        "conversation": store.get_conversation_snapshot(conv_id),
        "drafts": [d.model_dump() for d in store.get_drafts_for_merchant(req.merchant_id)],
        "quick_replies": _suggested_quick_replies(composed["send_as"], composed["cta"]),
    }


def _suggested_quick_replies(send_as: str, cta: str) -> list[str]:
    if send_as == "merchant_on_behalf":
        return ["1", "Yes, please book it", "Aaj busy hoon, call tomorrow", "STOP"]
    return [
        "Yes, please send the draft",
        "Ok lets do it. Whats next?",
        "Thank you for contacting us! Our team will respond shortly.",
        "Hindi mein bhejo",
        "Stop messaging me",
    ]


@router.post("/playground/reply")
async def lab_playground_reply(req: ReplyLabReq):
    store = get_demo_store()
    reply_res = process_reply(
        store,
        ReplyRequest(
            conversation_id=req.conversation_id,
            merchant_id=req.merchant_id,
            customer_id=req.customer_id,
            from_role=req.from_role,
            message=req.message,
            received_at=req.received_at,
            turn_number=req.turn_number,
        ),
        llm_client=_llm_client,
    )
    traces = store.get_traces(req.conversation_id)
    latest_trace = traces[-1].model_dump() if traces else None
    return {
        "reply": reply_res.model_dump(),
        "trace": latest_trace,
        "conversation": store.get_conversation_snapshot(req.conversation_id),
        "drafts": [d.model_dump() for d in store.get_drafts_for_merchant(req.merchant_id)],
    }


@router.post("/playground/reset")
async def lab_playground_reset():
    global _demo_store
    _demo_store = ContextStore()
    counts = load_dataset_into_store(_demo_store)
    return {"reset": True, "counts": counts}


@router.post("/drafts/{draft_id}/status")
async def lab_update_draft_status(draft_id: str, req: DraftActionReq):
    store = get_demo_store()
    if req.status not in ("approved", "rejected", "postponed"):
        raise HTTPException(status_code=400, detail="Invalid draft status")
    updated = store.update_draft_status(draft_id, req.status, req.note)
    if not updated:
        raise HTTPException(status_code=404, detail="Draft not found")
    return {"draft": updated.model_dump()}


@router.post("/merchant/{merchant_id}/generate-draft")
async def lab_generate_draft(merchant_id: str, req: GenerateDraftReq):
    store = get_demo_store()
    merchant = store.get_payload("merchant", merchant_id)
    if not merchant:
        raise HTTPException(status_code=404, detail="Merchant not found")
    category = store.get_payload("category", merchant.get("category_slug", ""))
    draft = generate_action_draft(req.draft_type, category, merchant, focus_topic=req.title)
    store.save_draft(draft)
    return {"draft": draft.model_dump()}


@router.post("/context-lab/mutate")
async def lab_context_mutate(req: ContextMutationReq):
    """Live Context Injection Lab: captures before/after AI composition, version bump, and cache invalidations."""
    store = get_demo_store()
    m_rec = store.get_context("merchant", req.merchant_id)
    if not m_rec:
        raise HTTPException(status_code=404, detail="Merchant not found")

    merchant_before = m_rec["payload"]
    cat_slug = merchant_before.get("category_slug", "")
    c_rec = store.get_context("category", cat_slug)
    category_before = c_rec["payload"] if c_rec else {}

    # Pick trigger
    t_rec = store.get_context("trigger", req.trigger_id) if req.trigger_id else None
    if t_rec:
        trigger_before = t_rec["payload"]
    else:
        m_trigs = [t["payload"] for t in store.list_contexts("trigger") if t["payload"].get("merchant_id") == req.merchant_id]
        trigger_before = m_trigs[0] if m_trigs else {
            "id": f"trg_lab_{req.merchant_id[:10]}",
            "scope": "merchant",
            "kind": "perf_dip",
            "source": "internal",
            "merchant_id": req.merchant_id,
            "customer_id": None,
            "payload": {"metric": "calls", "delta_pct": -0.15},
            "urgency": 3,
            "suppression_key": f"lab:{req.merchant_id}",
            "expires_at": "2026-12-31T00:00:00Z",
        }

    cust_before = store.get_payload("customer", req.customer_id) if req.customer_id else None

    # Ensure analytics cache is populated before mutation so invalidation counter proves real cache busting
    _ = analyze_merchant_business(category_before, merchant_before)
    store.set_cached_analytics(req.merchant_id, m_rec["version"], c_rec["version"] if c_rec else 0, _)
    invalidations_before = store.cache_invalidations_count()

    before_msg, before_trace = compose_message(
        category_before,
        merchant_before,
        trigger_before,
        cust_before,
        llm_client=_llm_client,
        versions={"category": c_rec["version"] if c_rec else 0, "merchant": m_rec["version"], "trigger": 1},
    )

    # Apply mutations with atomic version bumps
    merchant_after = copy.deepcopy(merchant_before)
    if req.new_ctr is not None:
        merchant_after.setdefault("performance", {})["ctr"] = req.new_ctr
    if req.new_views is not None:
        merchant_after.setdefault("performance", {})["views"] = req.new_views
    if req.new_calls is not None:
        merchant_after.setdefault("performance", {})["calls"] = req.new_calls
    if req.new_offer:
        merchant_after.setdefault("offers", []).insert(
            0, {"id": f"o_live_{uuid.uuid4().hex[:4]}", "title": req.new_offer, "status": "active"}
        )
    if req.new_language:
        merchant_after.setdefault("identity", {})["languages"] = [req.new_language]

    new_m_ver = m_rec["version"] + 1
    store.push_context("merchant", req.merchant_id, new_m_ver, merchant_after, utc_now_iso())

    new_c_ver = c_rec["version"] if c_rec else 1
    category_after = copy.deepcopy(category_before)
    trigger_after = copy.deepcopy(trigger_before)
    if req.new_digest_title:
        new_digest_id = f"d_live_{uuid.uuid4().hex[:6]}"
        category_after.setdefault("digest", []).insert(
            0,
            {
                "id": new_digest_id,
                "kind": "research",
                "title": req.new_digest_title,
                "source": req.new_digest_source or "Live Research Update 2026",
                "summary": req.new_digest_title,
                "actionable": "Share update with relevant customer segment",
            },
        )
        new_c_ver += 1
        store.push_context("category", cat_slug, new_c_ver, category_after, utc_now_iso())
        trigger_after = {
            "id": f"trg_live_digest_{uuid.uuid4().hex[:5]}",
            "scope": "merchant",
            "kind": "research_digest",
            "source": "external",
            "merchant_id": req.merchant_id,
            "customer_id": None,
            "payload": {"category": cat_slug, "top_item_id": new_digest_id},
            "urgency": 3,
            "suppression_key": f"live_digest:{new_digest_id}",
            "expires_at": "2026-12-31T00:00:00Z",
        }
        store.push_context("trigger", trigger_after["id"], 1, trigger_after, utc_now_iso())
    elif req.new_trigger_kind:
        trigger_after = {
            "id": f"trg_live_{uuid.uuid4().hex[:5]}",
            "scope": "customer" if req.customer_id else "merchant",
            "kind": req.new_trigger_kind,
            "source": "internal",
            "merchant_id": req.merchant_id,
            "customer_id": req.customer_id,
            "payload": {"metric": "calls", "delta_pct": -0.35},
            "urgency": 4,
            "suppression_key": f"live_{req.new_trigger_kind}_{uuid.uuid4().hex[:4]}",
            "expires_at": "2026-12-31T00:00:00Z",
        }
        store.push_context("trigger", trigger_after["id"], 1, trigger_after, utc_now_iso())

    cust_after = copy.deepcopy(cust_before) if cust_before else None
    consent_blocked = False
    if cust_after is not None and req.withdraw_customer_consent is not None:
        c_rec = store.get_context("customer", req.customer_id)
        c_ver = (c_rec["version"] if c_rec else 1) + 1
        if req.withdraw_customer_consent:
            cust_after.setdefault("preferences", {})["reminder_opt_in"] = False
            cust_after.setdefault("consent", {})["scope"] = []
        else:
            cust_after.setdefault("preferences", {})["reminder_opt_in"] = True
            cust_after.setdefault("consent", {})["scope"] = ["recall_reminders", "promotional_offers"]
        store.push_context("customer", req.customer_id, c_ver, cust_after, utc_now_iso())

    # Check if customer-scoped trigger is now blocked by consent
    if trigger_after.get("scope") == "customer" and req.customer_id:
        ranked = score_and_rank_triggers(store, "2026-04-26T10:35:00Z", [trigger_after["id"]])
        if ranked and not ranked[0].eligible:
            consent_blocked = True
            after_msg = {
                "body": f"[SUPPRESSED BY CONSENT GUARD] No message sent — reason: {ranked[0].suppression_reason}",
                "cta": "none",
                "send_as": "merchant_on_behalf",
                "rationale": f"Consent Guard blocked outbound customer message: {ranked[0].suppression_reason}",
            }
            after_trace = before_trace.model_copy(
                update={
                    "consent_status": ranked[0].suppression_reason or "blocked",
                    "why_vera_chose_this": "Consent Guard suppressed outbound message after customer consent withdrawal.",
                }
            )
        else:
            after_msg, after_trace = compose_message(
                category_after, merchant_after, trigger_after, cust_after, llm_client=_llm_client,
                versions={"category": new_c_ver, "merchant": new_m_ver, "trigger": 1},
                override_language=req.new_language,
            )
    else:
        after_msg, after_trace = compose_message(
            category_after, merchant_after, trigger_after, cust_after, llm_client=_llm_client,
            versions={"category": new_c_ver, "merchant": new_m_ver, "trigger": 1},
            override_language=req.new_language,
        )

    invalidations_after = store.cache_invalidations_count()
    return {
        "before": {"message": before_msg, "trace": before_trace.model_dump()},
        "after": {"message": after_msg, "trace": after_trace.model_dump()},
        "consent_blocked": consent_blocked,
        "versions": {"merchant_version": new_m_ver, "category_version": new_c_ver},
        "cache_invalidations_delta": invalidations_after - invalidations_before,
        "total_cache_invalidations": invalidations_after,
    }


@router.get("/eval-lab/scenarios")
async def lab_run_eval_scenarios():
    """Executes all 11 real backend evaluation scenarios on an ephemeral store and returns genuine observed results."""
    t_start = time.perf_counter()
    demo = get_demo_store()
    cat_dent = demo.get_payload("category", "dentists")
    m_meera = demo.get_payload("merchant", "m_001_drmeera_dentist_delhi")
    c_priya = demo.get_payload("customer", "c_001_priya_for_m001")
    t_digest = demo.get_payload("trigger", "trg_001_research_digest_dentists")
    t_recall = demo.get_payload("trigger", "trg_003_recall_due_priya")

    scenarios = []

    def _fresh_store() -> ContextStore:
        s = ContextStore()
        s.push_context("category", "dentists", 1, cat_dent, "2026-04-26T09:00:00Z")
        s.push_context("merchant", "m_001_drmeera_dentist_delhi", 1, m_meera, "2026-04-26T09:00:00Z")
        s.push_context("customer", "c_001_priya_for_m001", 1, c_priya, "2026-04-26T09:00:00Z")
        s.push_context("trigger", "trg_001_research_digest_dentists", 1, t_digest, "2026-04-26T09:00:00Z")
        s.push_context("trigger", "trg_003_recall_due_priya", 1, t_recall, "2026-04-26T09:00:00Z")
        return s

    # 1. Automated WhatsApp reply detection
    s1 = _fresh_store()
    auto_msg = "Thank you for contacting Dr. Meera's Dental Clinic! Our team will respond shortly."
    r1 = process_reply(s1, ReplyRequest(conversation_id="eval_auto", merchant_id="m_001_drmeera_dentist_delhi", from_role="merchant", message=auto_msg, received_at="2026-04-26T10:00:00Z", turn_number=2))
    r2 = process_reply(s1, ReplyRequest(conversation_id="eval_auto", merchant_id="m_001_drmeera_dentist_delhi", from_role="merchant", message=auto_msg, received_at="2026-04-26T10:05:00Z", turn_number=3))
    r3 = process_reply(s1, ReplyRequest(conversation_id="eval_auto", merchant_id="m_001_drmeera_dentist_delhi", from_role="merchant", message=auto_msg, received_at="2026-04-26T10:10:00Z", turn_number=4))
    p1 = r1.action == "send" and r2.action == "wait" and r3.action == "end"
    scenarios.append({
        "id": "auto_reply_detection",
        "title": "Automated WhatsApp Reply Detection",
        "input": f"3x canned reply: \"{auto_msg}\"",
        "expected": "Turn 1: flag owner (send) -> Turn 2: back off (wait 24h) -> Turn 3: close (end)",
        "observed": f"Turn 1: {r1.action} -> Turn 2: {r2.action} ({r2.wait_seconds}s) -> Turn 3: {r3.action}",
        "output_preview": r1.body or r3.rationale,
        "passed": p1,
    })

    # 2. Merchant says YES (intent-to-action)
    s2 = _fresh_store()
    r_yes = process_reply(s2, ReplyRequest(conversation_id="eval_yes", merchant_id="m_001_drmeera_dentist_delhi", from_role="merchant", message="Ok lets do it. Whats next?", received_at="2026-04-26T10:15:00Z", turn_number=2))
    qualifying = ["would you", "do you", "can you tell", "what if", "how about"]
    p2 = r_yes.action == "send" and bool(r_yes.body) and not any(q in r_yes.body.lower() for q in qualifying)
    scenarios.append({
        "id": "merchant_says_yes",
        "title": "Merchant Says YES (Intent-to-Action)",
        "input": "Ok lets do it. Whats next?",
        "expected": "Immediate action mode with generated draft + CONFIRM CTA (zero qualifying questions)",
        "observed": f"action={r_yes.action}, drafts_created={len(s2.get_drafts_for_merchant('m_001_drmeera_dentist_delhi'))}",
        "output_preview": r_yes.body,
        "passed": p2,
    })

    # 3. Hostile merchant
    s3 = _fresh_store()
    r_hos = process_reply(s3, ReplyRequest(conversation_id="eval_hos", merchant_id="m_001_drmeera_dentist_delhi", from_role="merchant", message="Stop messaging me. This is useless spam.", received_at="2026-04-26T10:20:00Z", turn_number=2))
    p3 = r_hos.action == "end" and s3.is_merchant_opted_out("m_001_drmeera_dentist_delhi", "2026-04-27T00:00:00Z")
    scenarios.append({
        "id": "hostile_merchant",
        "title": "Hostile Merchant Handling",
        "input": "Stop messaging me. This is useless spam.",
        "expected": "Graceful immediate end + 30-day merchant suppression",
        "observed": f"action={r_hos.action}, opted_out={s3.is_merchant_opted_out('m_001_drmeera_dentist_delhi', '2026-04-27T00:00:00Z')}",
        "output_preview": r_hos.rationale,
        "passed": p3,
    })

    # 4. STOP request
    s4 = _fresh_store()
    r_stop = process_reply(s4, ReplyRequest(conversation_id="eval_stop", merchant_id="m_001_drmeera_dentist_delhi", from_role="merchant", message="STOP", received_at="2026-04-26T10:22:00Z", turn_number=2))
    r_after = process_reply(s4, ReplyRequest(conversation_id="eval_stop", merchant_id="m_001_drmeera_dentist_delhi", from_role="merchant", message="Hello?", received_at="2026-04-26T10:25:00Z", turn_number=3))
    p4 = r_stop.action == "end" and r_after.action == "end"
    scenarios.append({
        "id": "stop_request",
        "title": "STOP Opt-Out & Persistent Suppression",
        "input": "STOP",
        "expected": "action=end and all subsequent turns stay suppressed",
        "observed": f"turn2={r_stop.action}, turn3={r_after.action}",
        "output_preview": r_stop.rationale,
        "passed": p4,
    })

    # 5. Duplicate trigger
    s5 = _fresh_store()
    t1 = process_tick(s5, "2026-04-26T10:30:00Z", ["trg_001_research_digest_dentists"])
    t2 = process_tick(s5, "2026-04-26T11:30:00Z", ["trg_001_research_digest_dentists"])
    p5 = len(t1.actions) == 1 and len(t2.actions) == 0
    scenarios.append({
        "id": "duplicate_trigger",
        "title": "Duplicate Trigger Suppression",
        "input": "Tick 1 & Tick 2 both pass trg_001_research_digest_dentists",
        "expected": "Tick 1 sends 1 action; Tick 2 suppresses duplicate suppression_key (0 actions)",
        "observed": f"Tick 1: {len(t1.actions)} action, Tick 2: {len(t2.actions)} actions",
        "output_preview": t1.actions[0].body if t1.actions else "",
        "passed": p5,
    })

    # 6. Expired trigger
    s6 = _fresh_store()
    t_exp = process_tick(s6, "2026-05-10T10:00:00Z", ["trg_001_research_digest_dentists"])
    p6 = len(t_exp.actions) == 0
    scenarios.append({
        "id": "expired_trigger",
        "title": "Expired Trigger Suppression",
        "input": "now=2026-05-10T10:00:00Z vs expires_at=2026-05-03T00:00:00Z",
        "expected": "Suppress expired trigger (0 actions)",
        "observed": f"actions={len(t_exp.actions)}",
        "output_preview": "Suppressed expired trigger trg_001_research_digest_dentists",
        "passed": p6,
    })

    # 7. Consent withdrawal
    s7 = _fresh_store()
    no_consent = copy.deepcopy(c_priya)
    no_consent["preferences"]["reminder_opt_in"] = False
    no_consent["consent"]["scope"] = []
    s7.push_context("customer", "c_001_priya_for_m001", 2, no_consent, "2026-04-26T10:00:00Z")
    t_cons = process_tick(s7, "2026-04-26T10:35:00Z", ["trg_003_recall_due_priya"])
    p7 = len(t_cons.actions) == 0
    scenarios.append({
        "id": "consent_withdrawal",
        "title": "Customer Consent Withdrawal",
        "input": "c_001_priya v2 with reminder_opt_in=false, scope=[]",
        "expected": "Block customer-facing recall message (0 actions)",
        "observed": f"actions={len(t_cons.actions)}",
        "output_preview": "Consent guard blocked outbound send to c_001_priya_for_m001",
        "passed": p7,
    })

    # 8. Hidden context update
    s8 = _fresh_store()
    cat_v2 = copy.deepcopy(cat_dent)
    cat_v2["digest"].insert(0, {
        "id": "d_hidden_new",
        "kind": "compliance",
        "title": "New DCI 2026 Digital Consent Rule",
        "source": "DCI Circular Nov 2026",
        "summary": "Clinics must archive digital consent for 36 months.",
        "actionable": "Enable consent log",
    })
    s8.push_context("category", "dentists", 2, cat_v2, "2026-04-26T10:50:00Z")
    trg_hidden = copy.deepcopy(t_digest)
    trg_hidden["id"] = "trg_hidden_new"
    trg_hidden["suppression_key"] = "hidden:test:v2"
    trg_hidden["payload"] = {"category": "dentists", "top_item_id": "d_hidden_new"}
    s8.push_context("trigger", "trg_hidden_new", 1, trg_hidden, "2026-04-26T10:50:00Z")
    t_hid = process_tick(s8, "2026-04-26T10:55:00Z", ["trg_hidden_new"])
    p8 = len(t_hid.actions) == 1 and "DCI Circular Nov 2026" in t_hid.actions[0].body
    scenarios.append({
        "id": "hidden_context_update",
        "title": "Hidden Mid-Test Context Update",
        "input": "Category v2 + unseen digest 'DCI Circular Nov 2026'",
        "expected": "Atomic replacement + immediate citation of unseen digest item",
        "observed": f"actions={len(t_hid.actions)}, cited={'DCI Circular Nov 2026' in (t_hid.actions[0].body if t_hid.actions else '')}",
        "output_preview": t_hid.actions[0].body if t_hid.actions else "",
        "passed": p8,
    })

    # 9. LLM failure fallback
    failing_llm = LLMClient()
    failing_llm.complete = lambda *a, **kw: None  # type: ignore[method-assign]
    msg_fb, tr_fb = compose_message(cat_dent, m_meera, t_digest, None, llm_client=failing_llm)
    p9 = bool(msg_fb["body"]) and tr_fb.generation_mode == "deterministic_fallback" and tr_fb.grounding_passed
    scenarios.append({
        "id": "llm_failure_fallback",
        "title": "LLM Failure & Offline Grounded Fallback",
        "input": "Simulated LLM outage (returns None)",
        "expected": "Seamless grounded deterministic composition with zero downtime",
        "observed": f"mode={tr_fb.generation_mode}, grounding_passed={tr_fb.grounding_passed}",
        "output_preview": msg_fb["body"],
        "passed": p9,
    })

    # 10. Hallucination prevention
    from vera.validator import validate_and_score_response
    bad_llm_body = "Hi Dr. Meera, 99% of clinics see ₹50,000 extra revenue! Check https://fake-url.com"
    q_hal = validate_and_score_response(bad_llm_body, "binary_yes_no", "vera", cat_dent, m_meera, t_digest, None, [])
    p10 = (not q_hal.passed) and ("url_present_in_body" in q_hal.violations) and any("ungrounded_number" in v for v in q_hal.violations)
    scenarios.append({
        "id": "hallucination_prevention",
        "title": "Anti-Hallucination Firewall",
        "input": bad_llm_body,
        "expected": "Reject ungrounded 99%, ₹50,000, and external URL before sending",
        "observed": f"passed={q_hal.passed}, violations={q_hal.violations}",
        "output_preview": f"Blocked violations: {', '.join(q_hal.violations)}",
        "passed": p10,
    })

    # 11. Multi-turn conversation memory + language switching
    s11 = _fresh_store()
    tick11 = process_tick(s11, "2026-04-26T10:35:00Z", ["trg_001_research_digest_dentists"])
    cid11 = tick11.actions[0].conversation_id
    r_m1 = process_reply(s11, ReplyRequest(conversation_id=cid11, merchant_id="m_001_drmeera_dentist_delhi", from_role="merchant", message="Yes, Hindi mein draft bhejo", received_at="2026-04-26T10:38:00Z", turn_number=2))
    r_m2 = process_reply(s11, ReplyRequest(conversation_id=cid11, merchant_id="m_001_drmeera_dentist_delhi", from_role="merchant", message="Confirm", received_at="2026-04-26T10:40:00Z", turn_number=3))
    conv11 = s11.get_conversation_snapshot(cid11)
    p11 = (
        r_m1.action == "send"
        and r_m2.action == "send"
        and conv11 is not None
        and conv11.get("preferred_language") == "hi-en mix"
        and len(conv11.get("turns", [])) >= 5
    )
    scenarios.append({
        "id": "multi_turn_memory",
        "title": "Multi-Turn Memory & Language Switching",
        "input": "Turn 2: 'Yes, Hindi mein draft bhejo' -> Turn 3: 'Confirm'",
        "expected": "Switches language to hi-en mix, remembers draft, approves on Confirm",
        "observed": f"lang={conv11.get('preferred_language') if conv11 else '?'}, turns={len(conv11.get('turns', [])) if conv11 else 0}",
        "output_preview": r_m2.body,
        "passed": p11,
    })

    elapsed_ms = round((time.perf_counter() - t_start) * 1000, 2)
    passed_count = sum(1 for sc in scenarios if sc["passed"])
    return {
        "total": len(scenarios),
        "passed": passed_count,
        "elapsed_ms": elapsed_ms,
        "scenarios": scenarios,
    }


@router.get("/eval-lab/baseline-comparison")
async def lab_baseline_comparison():
    store = get_demo_store()
    pairs = load_test_pairs()
    eval_tuples = []
    for p in pairs[:10]:
        trg = store.get_payload("trigger", p["trigger_id"])
        mer = store.get_payload("merchant", p["merchant_id"])
        if not (trg and mer):
            continue
        cat = store.get_payload("category", mer.get("category_slug", ""))
        cust = store.get_payload("customer", p["customer_id"]) if p.get("customer_id") else None
        eval_tuples.append((cat or {}, mer, trg, cust))
    return compare_baseline_vs_vera(eval_tuples)
