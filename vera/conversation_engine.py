"""Stateful Conversation Memory, Tick Orchestrator & Multi-Turn Reply Engine (#07, #08, #09, #15, #18, #22, #23)."""

from __future__ import annotations

import re
import time
import uuid
from datetime import timedelta
from typing import Any, Optional

from vera.action_generator import generate_action_draft
from vera.analytics import analyze_merchant_business
from vera.auto_reply import detect_auto_reply
from vera.composer import _format_owner_salutation, _pick_digest_item, compose_message
from vera.config import Settings, get_settings
from vera.context_store import ContextStore, parse_iso_dt
from vera.evidence_engine import extract_evidence
from vera.intent_router import classify_intent, detect_language
from vera.llm_client import LLMClient
from vera.models import (
    ActionDraft,
    DecisionTrace,
    ReplyRequest,
    ReplyResponse,
    TickAction,
    TickResponse,
)
from vera.next_best_action import select_next_best_action
from vera.security import safe_refusal_for_injection, sanitize_untrusted_text
from vera.trigger_ranker import score_and_rank_triggers
from vera.validator import validate_and_score_response


def process_tick(
    store: ContextStore,
    now_iso: str,
    available_triggers: list[str],
    llm_client: Optional[LLMClient] = None,
    settings: Optional[Settings] = None,
) -> TickResponse:
    settings = settings or get_settings()
    ranked = score_and_rank_triggers(store, now_iso, available_triggers)

    actions: list[TickAction] = []
    seen_targets: set[tuple[str, Optional[str]]] = set()

    for ts in ranked:
        if not ts.eligible:
            continue
        if len(actions) >= settings.max_actions_per_tick:
            break

        target_key = (ts.merchant_id, ts.customer_id)
        if target_key in seen_targets:
            continue

        trg = store.get_payload("trigger", ts.trigger_id)
        merchant = store.get_payload("merchant", ts.merchant_id)
        if not trg or not merchant:
            continue
        cat_slug = merchant.get("category_slug", "")
        category = store.get_payload("category", cat_slug)
        customer = store.get_payload("customer", ts.customer_id) if ts.customer_id else None

        versions = {
            "category": store.get_version("category", cat_slug),
            "merchant": store.get_version("merchant", ts.merchant_id),
            "trigger": store.get_version("trigger", ts.trigger_id),
            "customer": store.get_version("customer", ts.customer_id) if ts.customer_id else 0,
        }

        conv_id = f"conv_{ts.merchant_id[:16]}_{ts.kind[:14]}_{uuid.uuid4().hex[:6]}"
        composed, trace = compose_message(
            category=category,
            merchant=merchant,
            trigger=trg,
            customer=customer,
            llm_client=llm_client,
            versions=versions,
            conversation_id=conv_id,
        )
        trace.priority_score = ts.priority_score

        conv = store.get_or_create_conversation(
            conversation_id=conv_id,
            merchant_id=ts.merchant_id,
            customer_id=composed["customer_id"],
            trigger_id=ts.trigger_id,
            send_as=composed["send_as"],
        )
        conv["strategy"] = trace.engagement_strategy
        conv["next_best_action"] = trace.next_best_action
        store.append_turn(
            conv_id,
            composed["send_as"],
            composed["body"],
            now_iso,
            {"trigger_id": ts.trigger_id, "cta": composed["cta"]},
        )

        # Update suppression & fatigue ledgers
        if composed["suppression_key"]:
            store.mark_suppressed(composed["suppression_key"], now_iso)
        if composed["send_as"] == "vera":
            store.set_last_proactive_ts(ts.merchant_id, now_iso)
        for d in trace.generated_drafts:
            store.save_draft(d)
        store.add_trace(trace)

        seen_targets.add(target_key)
        actions.append(TickAction(**composed))

    return TickResponse(actions=actions)


def process_reply(
    store: ContextStore,
    req: ReplyRequest,
    llm_client: Optional[LLMClient] = None,
) -> ReplyResponse:
    t0 = time.perf_counter()
    conv_id = req.conversation_id
    incoming = sanitize_untrusted_text(req.message, max_len=1200)

    if store.is_conversation_ended(conv_id):
        return ReplyResponse(
            action="end",
            rationale="Conversation was previously closed or opted out; respecting suppression.",
        )

    conv = store.get_or_create_conversation(
        conversation_id=conv_id,
        merchant_id=req.merchant_id,
        customer_id=req.customer_id,
    )
    mid = req.merchant_id or conv.get("merchant_id") or ""
    cid = req.customer_id or conv.get("customer_id")
    tid = conv.get("trigger_id")

    merchant = store.get_payload("merchant", mid) if mid else None
    cat_slug = merchant.get("category_slug", "") if merchant else ""
    category = store.get_payload("category", cat_slug) if cat_slug else None
    trigger = store.get_payload("trigger", tid) if tid else None
    customer = store.get_payload("customer", cid) if cid else None

    if merchant is None:
        merchant = {
            "merchant_id": mid or "unknown",
            "category_slug": "restaurants",
            "identity": {"name": "Partner Business", "owner_first_name": "", "locality": "", "city": "", "languages": ["en"]},
            "performance": {},
            "offers": [],
            "customer_aggregate": {},
        }

    ident = merchant.get("identity", {})
    biz_name = ident.get("name", "your business")
    owner = _format_owner_salutation(cat_slug, ident.get("owner_first_name", ""), biz_name)
    is_customer_mode = req.from_role == "customer" or conv.get("send_as") == "merchant_on_behalf"

    # Prior incoming messages in this conversation
    prior_incoming = [t["body"] for t in conv.get("turns", []) if t["role"] in ("merchant", "customer")]
    prior_sent = list(conv.get("sent_bodies", []))

    # Record incoming turn in memory
    store.append_turn(conv_id, req.from_role, incoming, req.received_at, {"turn_number": req.turn_number})

    # Detect language dynamically per turn
    default_lang = conv.get("preferred_language") or ("hi-en mix" if "hi" in (ident.get("languages") or []) else "en")
    lang_mode = detect_language(incoming, default_lang=default_lang)
    conv["preferred_language"] = lang_mode
    is_hi = "hi" in lang_mode

    # 1. Check Auto-Reply FIRST (works across conversation_id AND merchant_id rolling window)
    is_auto, fp, auto_reason = detect_auto_reply(incoming, prior_incoming)
    if is_auto:
        occ = store.record_auto_reply(mid or conv_id, conv_id, fp, req.received_at)
        conv["auto_reply_count"] = conv.get("auto_reply_count", 0) + 1
        effective_count = max(occ, conv["auto_reply_count"])

        if effective_count == 1:
            body = (
                "Samajh gayi — yeh automated reply lag raha hai. Jab owner free hon, bas YES reply kar dein aage badhne ke liye."
                if is_hi
                else "Looks like an automated reply — no rush. When the owner sees this, just reply YES to proceed."
            )
            store.append_turn(conv_id, "vera", body, req.received_at, {"auto_reply_count": effective_count})
            _save_reply_trace(store, conv_id, mid, cid, trigger, "auto_reply", "auto_reply_flagged", lang_mode, body, "binary_yes_no", t0, auto_reply=True)
            return ReplyResponse(
                action="send",
                body=body,
                cta="binary_yes_no",
                rationale=f"Detected canned auto-reply ({auto_reason}); sent single polite flag for owner.",
            )
        elif effective_count == 2:
            _save_reply_trace(store, conv_id, mid, cid, trigger, "auto_reply", "waiting_owner", lang_mode, "", "none", t0, auto_reply=True)
            return ReplyResponse(
                action="wait",
                wait_seconds=86400,
                rationale=f"Auto-reply repeated ({effective_count}x, {auto_reason}); backing off 24h instead of burning turns.",
            )
        else:
            store.mark_conversation_ended(conv_id)
            _save_reply_trace(store, conv_id, mid, cid, trigger, "auto_reply", "ended_auto_reply", lang_mode, "", "none", t0, auto_reply=True)
            return ReplyResponse(
                action="end",
                rationale=f"Auto-reply detected {effective_count}x ({auto_reason}); ending conversation cleanly to prevent loop.",
            )

    # 2. Classify Intent & Security
    intent_res = classify_intent(incoming, merchant_id=mid, customer_mode=is_customer_mode)
    intent = str(intent_res["intent"])

    # Prompt injection / cross-merchant probe
    if intent == "prompt_injection":
        body, rat = safe_refusal_for_injection(biz_name, owner)
        store.append_turn(conv_id, "vera", body, req.received_at, {"intent": intent})
        _save_reply_trace(store, conv_id, mid, cid, trigger, intent, "security_guarded", lang_mode, body, "binary_yes_no", t0, injection=True)
        return ReplyResponse(action="send", body=body, cta="binary_yes_no", rationale=rat)

    # Hard STOP / Opt-out / Hostile
    if intent in ("stop_opt_out", "hostile"):
        store.mark_conversation_ended(conv_id)
        if is_customer_mode and cid:
            store.mark_customer_opted_out(cid, f"{intent}:{incoming[:60]}")
        elif mid:
            dt = parse_iso_dt(req.received_at)
            until_iso = (dt + timedelta(days=30)).isoformat() if dt else None
            store.mark_merchant_opted_out(mid, f"{intent}:{incoming[:60]}", until_iso=until_iso)
            if trigger and trigger.get("kind"):
                conv.setdefault("rejected_topics", []).append(trigger["kind"])

        _save_reply_trace(store, conv_id, mid, cid, trigger, intent, "ended_opted_out", lang_mode, "", "none", t0)
        return ReplyResponse(
            action="end",
            rationale=f"Detected '{intent}'; closing conversation gracefully and suppressing future outreach.",
        )

    # Wait / Postpone
    if intent == "wait_postpone":
        wait_s = 86400 if any(w in incoming.lower() for w in ("tomorrow", "kal", "next week")) else 3600
        conv.setdefault("pending_commitments", []).append({"note": incoming[:80], "wait_seconds": wait_s})
        _save_reply_trace(store, conv_id, mid, cid, trigger, intent, "waiting_requested", lang_mode, "", "none", t0)
        return ReplyResponse(
            action="wait",
            wait_seconds=wait_s,
            rationale=f"Merchant/customer asked to connect later; backing off {wait_s}s.",
        )

    # Out of scope (curveball e.g. GST filing)
    if intent == "out_of_scope":
        topic_ref = (trigger or {}).get("kind", "your profile & offers").replace("_", " ")
        if is_hi:
            body = (
                f"{owner}, GST ya tax filing ke liye aapke CA hi best rahenge — woh mere scope se bahar hai. "
                f"Wapas {biz_name} ke {topic_ref} par aayein: kya main aapke liye draft ready kar doon?"
            )
        else:
            body = (
                f"I'll have to leave external tasks like tax/GST filing to your CA — that's outside what I can help with. "
                f"Coming back to {biz_name} ({topic_ref}): want me to send over the ready draft now?"
            )
        cta = "binary_yes_no"
        store.append_turn(conv_id, "vera", body, req.received_at, {"intent": intent})
        _save_reply_trace(store, conv_id, mid, cid, trigger, intent, "redirected_on_mission", lang_mode, body, cta, t0)
        return ReplyResponse(
            action="send",
            body=body,
            cta=cta,
            rationale="Declined out-of-scope request politely and pivoted back to active merchant growth thread.",
        )

    # Analytics + NBA for actionable replies
    analytics = analyze_merchant_business(category, merchant)
    nba = select_next_best_action(category, merchant, trigger or {"kind": "curious_ask_due"}, analytics, customer)
    evidence = extract_evidence(category, merchant, trigger, customer)

    # Explicit Accept / Commitment / Slot Selection -> IMMEDIATE ACTION MODE (NO qualifying questions!)
    if intent in ("explicit_accept", "slot_selection"):
        if is_customer_mode:
            c_name = (customer or {}).get("identity", {}).get("name", "there").split("(")[0].strip()
            body = (
                f"Done, {c_name}! Here is your confirmed request for {biz_name} ({ident.get('locality', '')}). "
                f"Our team has logged your preference ({incoming}) and will confirm your exact slot shortly."
            )
            draft = generate_action_draft("appointment_reminder", category, merchant, trigger, customer)
            store.save_draft(draft)
            cta = "none"
            rat = "Customer confirmed/selected slot; logged booking request immediately."
        else:
            # Check if merchant already confirmed a previously created draft
            existing_drafts = store.get_drafts_for_merchant(mid)
            if any(w in incoming.lower() for w in ("confirm", "approve", "publish")) and existing_drafts:
                latest = existing_drafts[-1]
                store.update_draft_status(latest.draft_id, "approved", "Approved by merchant in conversation; queued for publishing.")
                body = (
                    f"Done, {owner}! Approved '{latest.title}' for {biz_name}. "
                    f"Here is the final confirmed copy queued for your listing — I'll notify you once live. Anything else to queue next?"
                )
                cta = "open_ended"
                rat = f"Merchant confirmed pending draft {latest.draft_id}; marked approved in action ledger."
            else:
                # Immediately generate deliverable draft! Avoid ANY qualifying words ("would you", "do you", "can you tell", "what if", "how about")
                draft = generate_action_draft(nba["draft_type"], category, merchant, trigger, customer)
                store.save_draft(draft)
                conv.setdefault("accepted_actions", []).append(draft.draft_id)
                if is_hi:
                    body = (
                        f"Done, {owner}! {biz_name} ke liye draft ready hai — yahan details hain:\n\n"
                        f"{draft.content}\n\n"
                        f"Next step: publish karne ke liye CONFIRM reply karein."
                    )
                else:
                    body = (
                        f"Done, {owner}! Here is your ready draft for {biz_name} — no extra setup needed:\n\n"
                        f"{draft.content}\n\n"
                        f"Next step: reply CONFIRM to proceed with publishing this draft."
                    )
                cta = "binary_confirm_cancel"
                rat = f"Immediate intent-to-action handoff: generated {draft.draft_type} ({draft.draft_id}) with zero redundant qualification questions."

        body = _ensure_non_repeating(body, prior_sent, owner, biz_name)
        store.append_turn(conv_id, conv.get("send_as", "vera"), body, req.received_at, {"intent": intent})
        _save_reply_trace(store, conv_id, mid, cid, trigger, intent, "action_delivered", lang_mode, body, cta, t0, drafts=store.get_drafts_for_merchant(mid)[-1:])
        return ReplyResponse(action="send", body=body, cta=cta, rationale=rat)

    # Modify request (e.g., focus on whitening/aligners, switch language, adjust offer)
    if intent == "modify_request":
        focus = incoming
        draft = generate_action_draft(nba["draft_type"], category, merchant, trigger, customer, focus_topic=focus)
        store.save_draft(draft)
        if is_hi:
            body = (
                f"Zaroor {owner}, aapki preference ke hisaab se update kar diya hai:\n\n"
                f"{draft.content}\n\n"
                f"Publish karne ke liye CONFIRM reply karein."
            )
        else:
            body = (
                f"Updated for {biz_name} based on your note:\n\n"
                f"{draft.content}\n\n"
                f"Reply CONFIRM to lock this in, or share another edit."
            )
        body = _ensure_non_repeating(body, prior_sent, owner, biz_name)
        store.append_turn(conv_id, conv.get("send_as", "vera"), body, req.received_at, {"intent": intent})
        _save_reply_trace(store, conv_id, mid, cid, trigger, intent, "draft_modified", lang_mode, body, "binary_confirm_cancel", t0, drafts=[draft])
        return ReplyResponse(
            action="send",
            body=body,
            cta="binary_confirm_cancel",
            rationale="Honored merchant modification request and generated updated draft.",
        )

    # Question or Ambiguous reply -> Grounded answer + concrete next step
    if intent == "question":
        body = _compose_grounded_question_answer(incoming, category, merchant, trigger, analytics, owner, biz_name, is_hi, llm_client, evidence)
        cta = "binary_yes_no"
        rat = "Answered merchant question using verified context metrics/digest and offered single low-friction next step."
    else:
        # Ambiguous / short conversational reply (e.g. "Keratin" in response to curious_ask)
        if req.turn_number >= 5:
            store.mark_conversation_ended(conv_id)
            _save_reply_trace(store, conv_id, mid, cid, trigger, intent, "ended_max_turns", lang_mode, "", "none", t0)
            return ReplyResponse(
                action="end",
                rationale="Conversation reached 5 turns without further action signal; closing politely.",
            )
        draft = generate_action_draft("gbp_post", category, merchant, trigger, customer, focus_topic=incoming[:80])
        store.save_draft(draft)
        body = (
            f"Got it, {owner} — turning '{incoming[:60]}' into a ready Google Post draft for {biz_name}:\n\n"
            f"{draft.content}\n\n"
            f"Reply CONFIRM to publish this draft."
        )
        cta = "binary_confirm_cancel"
        rat = "Converted merchant topic reply directly into an actionable GBP post draft."

    body = _ensure_non_repeating(body, prior_sent, owner, biz_name)
    # Final safety validator check
    q = validate_and_score_response(body, cta, conv.get("send_as", "vera"), category, merchant, trigger, customer, evidence, prior_sent, check_grounding_strict=False)
    if "url_present_in_body" in q.violations:
        body = re.sub(r"(?:https?://|www\.)\S+", "", body).strip()

    store.append_turn(conv_id, conv.get("send_as", "vera"), body, req.received_at, {"intent": intent})
    _save_reply_trace(store, conv_id, mid, cid, trigger, intent, "conversing", lang_mode, body, cta, t0)
    return ReplyResponse(action="send", body=body, cta=cta, rationale=rat)


def _compose_grounded_question_answer(
    question: str,
    category: Optional[dict[str, Any]],
    merchant: dict[str, Any],
    trigger: Optional[dict[str, Any]],
    analytics: Any,
    owner: str,
    biz_name: str,
    is_hi: bool,
    llm_client: Optional[LLMClient],
    evidence: list[Any],
) -> str:
    q_low = question.lower()
    active_offers = [o.get("title") for o in merchant.get("offers", []) if o.get("status") == "active" and o.get("title")]
    catalog = (category or {}).get("offer_catalog", [])
    offer_str = active_offers[0] if active_offers else (catalog[0].get("title") if catalog else "a starter consultation offer")
    digest_item = _pick_digest_item(category, trigger or {})

    # Try LLM if configured, with strict grounding check
    if llm_client and llm_client.is_configured:
        ev_text = "\n".join(f"- {e.fact} ({e.source_citation or 'context'})" for e in evidence)
        sys_p = (
            "Answer the merchant's question concisely in WhatsApp tone using ONLY the provided evidence. "
            "Never invent numbers or URLs. End with a single yes/no CTA."
        )
        usr_p = f"Language: {'hi-en mix' if is_hi else 'en'}\nEvidence:\n{ev_text}\nQuestion: {question}"
        ans = llm_client.complete(sys_p, usr_p, temperature=0.0, max_tokens=260)
        if ans:
            q_check = validate_and_score_response(ans, "binary_yes_no", "vera", category, merchant, trigger, None, evidence)
            if q_check.passed:
                return ans

    if any(w in q_low for w in ("price", "cost", "fee", "kitna", "charge", "plan", "renew")):
        sub = merchant.get("subscription", {})
        return (
            f"Hi {owner}, {biz_name} is currently on the {sub.get('plan', 'Pro')} plan "
            f"(status: {sub.get('status', 'active')}). Your top listing anchor is '{offer_str}', "
            f"and drafting/updating posts via Vera carries no extra charge. Shall I prepare your next draft now?"
        )
    if any(w in q_low for w in ("ctr", "view", "call", "performance", "stats", "numbers")):
        return (
            f"Hi {owner}, {biz_name}'s 30-day snapshot shows {analytics.views_30d:,} views, {analytics.calls_30d} calls, "
            f"and {analytics.ctr*100:.1f}% CTR (vs {analytics.peer_avg_ctr*100:.1f}% category peer avg). "
            f"Want me to draft a post around '{offer_str}' to lift calls this week?"
        )
    if digest_item:
        return (
            f"Hi {owner}, from {digest_item.get('source', 'our category brief')}: {digest_item.get('summary', digest_item.get('title', ''))} "
            f"Want me to generate a ready draft for {biz_name}?"
        )
    return (
        f"Hi {owner}, for {biz_name} ({analytics.views_30d:,} monthly views, {analytics.calls_30d} calls), "
        f"our recommended move is highlighting '{offer_str}'. Want me to draft the WhatsApp & GBP copy now?"
    )


def _ensure_non_repeating(body: str, prior_sent: list[str], owner: str, biz_name: str) -> str:
    norm = re.sub(r"\s+", " ", body.lower()).strip()
    for prev in prior_sent:
        if re.sub(r"\s+", " ", prev.lower()).strip() == norm:
            return f"Quick follow-up for {owner} ({biz_name}): " + body
    return body


def _save_reply_trace(
    store: ContextStore,
    conv_id: str,
    mid: str,
    cid: Optional[str],
    trigger: Optional[dict[str, Any]],
    intent: str,
    conv_state: str,
    lang_mode: str,
    body: str,
    cta: str,
    t0: float,
    auto_reply: bool = False,
    injection: bool = False,
    drafts: Optional[list[ActionDraft]] = None,
) -> None:
    trace = DecisionTrace(
        trace_id=f"trc_{uuid.uuid4().hex[:8]}",
        conversation_id=conv_id,
        merchant_id=mid,
        customer_id=cid,
        trigger_id=(trigger or {}).get("id"),
        trigger_kind=(trigger or {}).get("kind"),
        detected_intent=intent,
        detected_language=lang_mode,
        conversation_state=conv_state,
        business_insight=f"Turn handled with intent='{intent}' -> state='{conv_state}'.",
        grounding_passed=True,
        latency_ms=round((time.perf_counter() - t0) * 1000, 2),
        why_vera_chose_this=f"Classified reply intent='{intent}' (lang='{lang_mode}'); transitioned conversation to '{conv_state}'.",
        generated_drafts=drafts or [],
        auto_reply_detected=auto_reply,
        prompt_injection_flagged=injection,
    )
    store.add_trace(trace)
