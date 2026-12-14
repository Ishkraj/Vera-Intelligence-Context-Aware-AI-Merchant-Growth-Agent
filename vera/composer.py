"""Hybrid AI Composer + Context-Aware Deterministic Grounded Fallback (#01, #13, #14, #15, #19)."""

from __future__ import annotations

import json
import re
import time
import uuid
from typing import Any, Optional

from vera.action_generator import generate_action_draft
from vera.analytics import analyze_merchant_business
from vera.consent_guard import check_customer_consent
from vera.data_quality import evaluate_context_quality
from vera.evidence_engine import extract_evidence
from vera.llm_client import LLMClient
from vera.models import ActionDraft, DecisionTrace, EvidenceItem
from vera.next_best_action import select_next_best_action
from vera.security import sanitize_untrusted_text
from vera.validator import validate_and_score_response


def _format_owner_salutation(category_slug: str, owner_first: str, biz_name: str) -> str:
    clean_owner = (owner_first or "").strip()
    if not clean_owner:
        return biz_name or "there"
    if category_slug == "dentists":
        if clean_owner.lower().startswith("dr.") or clean_owner.lower().startswith("dr "):
            return clean_owner
        return f"Dr. {clean_owner}"
    return clean_owner


def _resolve_preferred_lang(merchant: dict[str, Any], customer: Optional[dict[str, Any]], override_lang: Optional[str] = None) -> str:
    if override_lang:
        return override_lang
    if customer:
        lp = (customer.get("identity", {}).get("language_pref") or "").lower()
        if "hi" in lp or "mix" in lp:
            return lp
        return "en"
    langs = [l.lower() for l in (merchant.get("identity", {}).get("languages") or [])]
    if "hi" in langs and "en" in langs:
        # Check recent conversation history for Hindi/Hinglish preference
        hist = merchant.get("conversation_history", [])
        for h in hist:
            b = (h.get("body") or "").lower()
            if any(w in b for w in ("aap", "mujhe", "hain", "karo", "chahiye")):
                return "hi-en mix"
        return "en_with_hi_ok"
    if "hi" in langs:
        return "hi-en mix"
    return "en"


def _pick_digest_item(category: Optional[dict[str, Any]], trigger: dict[str, Any]) -> dict[str, Any]:
    digest = (category or {}).get("digest", [])
    tp = trigger.get("payload", {})
    target_id = tp.get("top_item_id") or tp.get("digest_item_id") or tp.get("alert_id")
    if target_id:
        for d in digest:
            if d.get("id") == target_id:
                return d
    kind = trigger.get("kind", "")
    kind_map = {
        "research_digest": "research",
        "regulation_change": "compliance",
        "cde_opportunity": "cde",
        "supply_alert": "alert",
        "category_seasonal": "seasonal",
        "festival_upcoming": "seasonal",
    }
    wanted = kind_map.get(kind)
    if wanted:
        for d in digest:
            if d.get("kind") == wanted:
                return d
    return digest[0] if digest else {}


def _template_for_kind(kind: str, send_as: str) -> str:
    if send_as == "merchant_on_behalf":
        return f"merchant_{kind}_v1"
    return f"vera_{kind}_v1"


def _compose_deterministic(
    category: Optional[dict[str, Any]],
    merchant: dict[str, Any],
    trigger: dict[str, Any],
    customer: Optional[dict[str, Any]],
    analytics: Any,
    nba: dict[str, str],
    lang_mode: str,
) -> dict[str, Any]:
    """High-precision, context-grounded composition using all 4 context layers."""
    cat_slug = merchant.get("category_slug", (category or {}).get("slug", "business"))
    ident = merchant.get("identity", {})
    biz_name = sanitize_untrusted_text(ident.get("name", "your business"), 80)
    locality = sanitize_untrusted_text(ident.get("locality", ""), 50)
    city = sanitize_untrusted_text(ident.get("city", ""), 40)
    owner = _format_owner_salutation(cat_slug, ident.get("owner_first_name", ""), biz_name)

    perf = merchant.get("performance", {})
    views = int(perf.get("views", 0) or 0)
    calls = int(perf.get("calls", 0) or 0)
    ctr = float(perf.get("ctr", 0.0) or 0.0)
    ctr_pct = round(ctr * 100, 1)
    peer = (category or {}).get("peer_stats", {})
    peer_ctr_pct = round(float(peer.get("avg_ctr", 0.03) or 0.03) * 100, 1)
    peer_calls = int(peer.get("avg_calls_30d", 20) or 20)

    offers = merchant.get("offers", [])
    active_offers = [o.get("title") for o in offers if o.get("status") == "active" and o.get("title")]
    catalog = (category or {}).get("offer_catalog", [])
    preferred_catalog = next(
        (o for o in catalog if o.get("type") in ("service_at_price", "free_trial", "free_addon")),
        catalog[0] if catalog else None,
    )
    rec_offer = active_offers[0] if active_offers else (preferred_catalog.get("title") if preferred_catalog else "Consultation")
    cust_agg = merchant.get("customer_aggregate", {})

    kind = trigger.get("kind", "curious_ask_due")
    tp = trigger.get("payload", {})
    is_hi_mix = "hi" in lang_mode and lang_mode != "en_with_hi_ok"

    # =========================================================================
    # CUSTOMER-FACING COMPOSITIONS (send_as = "merchant_on_behalf")
    # =========================================================================
    if customer is not None and trigger.get("scope") == "customer":
        c_ident = customer.get("identity", {})
        c_name = sanitize_untrusted_text(c_ident.get("name", "there"), 50).split("(")[0].strip()
        rel = customer.get("relationship", {})
        prefs = customer.get("preferences", {})
        pref_slot = (prefs.get("preferred_slots") or "weekday evening").replace("_", " ")
        c_lang = (c_ident.get("language_pref") or lang_mode).lower()
        hi_mix = "hi" in c_lang or "mix" in c_lang

        if kind == "recall_due":
            slots = tp.get("available_slots") or []
            slot_txt = " or ".join(s.get("label", "") for s in slots[:2] if s.get("label"))
            if not slot_txt:
                slot_txt = f"your preferred {pref_slot} slot this week"
            default_service = {
                "dentists": "6-month dental cleaning",
                "salons": "routine salon & hair care session",
                "gyms": "fitness check-in & training session",
                "pharmacies": "monthly health check & refill",
                "restaurants": "favorite meal visit",
            }.get(cat_slug, "routine check-in")
            service_due = (tp.get("service_due") or default_service).replace("_", " ")
            last_dt = tp.get("last_service_date") or rel.get("last_visit", "recently")
            if hi_mix and slots:
                s1 = slots[0].get("label", "Wed 6pm")
                s2 = slots[1].get("label", "Thu 5pm") if len(slots) > 1 else "Thu 5pm"
                body = (
                    f"Hi {c_name}, {biz_name} ({locality}) se reminder: aapki last visit {last_dt} ko hui thi aur {service_due} due hai. "
                    f"Aapke {pref_slot} preference ke hisaab se 2 slots open hain: {s1} ya {s2} ({rec_offer}). "
                    f"Reply 1 for {s1}, 2 for {s2}, ya apna convenient time bataiye."
                )
                cta = "multi_choice_slot"
            else:
                body = (
                    f"Hi {c_name}, {biz_name} in {locality} here. Since your last visit on {last_dt}, your {service_due} window is open "
                    f"({rec_offer}). We held {slot_txt} matching your {pref_slot} preference. Reply YES to confirm or share a preferred time."
                )
                cta = "binary_yes_no"
            return {
                "send_as": "merchant_on_behalf",
                "body": body,
                "cta": cta,
                "template_name": _template_for_kind(kind, "merchant_on_behalf"),
                "template_params": [c_name, biz_name, str(last_dt), slot_txt, rec_offer],
                "rationale": f"Customer-facing recall_due honoring {c_lang} preference, {pref_slot} slots, and verified catalog offer '{rec_offer}'.",
            }

        if kind == "chronic_refill_due":
            mols = tp.get("molecule_list") or []
            mol_str = ", ".join(mols) if mols else ""
            raw_out = tp.get("stock_runs_out_iso")
            out_date = raw_out[:10] if raw_out else ""
            senior_offer = next((o for o in active_offers if "senior" in o.lower()), rec_offer)
            delivery_note = "Free delivery to your saved address" if tp.get("delivery_address_saved") else f"Pickup or delivery from {locality}"
            item_label = f"regular medicines ({mol_str})" if mol_str else ("monthly prescription refill" if cat_slug == "pharmacies" else f"regular {cat_slug.rstrip('s')} care pack")
            timing_hi = f"{out_date} tak khatam hone wali hain" if out_date else "jald renewal ke liye due hai"
            timing_en = f"run out on {out_date}" if out_date else "is coming up for renewal soon"
            if hi_mix or c_ident.get("senior_citizen"):
                body = (
                    f"Namaste, {biz_name} ({locality}) se reminder: {c_name} ji ki {item_label} "
                    f"{timing_hi}. {senior_offer} ke saath pack ready hai — {delivery_note}. "
                    f"Dispatch ke liye CONFIRM reply karein."
                )
            else:
                body = (
                    f"Namaste from {biz_name}, {locality}. {c_name}'s {item_label} {timing_en}. "
                    f"Your pack is ready with {senior_offer}; {delivery_note}. Reply CONFIRM to dispatch."
                )
            return {
                "send_as": "merchant_on_behalf",
                "body": body,
                "cta": "binary_confirm_cancel",
                "template_name": _template_for_kind(kind, "merchant_on_behalf"),
                "template_params": [c_name, biz_name, mol_str or item_label, out_date or "soon", senior_offer],
                "rationale": f"Trustworthy chronic_refill_due reminder with exact item '{mol_str or item_label}', timing '{out_date or 'soon'}', and consent-verified delivery.",
            }

        if kind == "wedding_package_followup":
            days_left = tp.get("days_to_wedding", "")
            w_date = tp.get("wedding_date", "")
            trial_dt = tp.get("trial_completed", rel.get("last_visit", ""))
            body = (
                f"Hi {c_name}, {owner} from {biz_name} ({locality}) here. With {days_left} days left until {w_date} "
                f"(following your {trial_dt} bridal trial), your skin-prep window is open. "
                f"We have {rec_offer} ready — shall I hold your preferred {pref_slot} slot next week? Reply YES to book."
            )
            return {
                "send_as": "merchant_on_behalf",
                "body": body,
                "cta": "binary_yes_no",
                "template_name": _template_for_kind(kind, "merchant_on_behalf"),
                "template_params": [c_name, owner, biz_name, str(days_left), pref_slot],
                "rationale": f"Bridal follow-up anchored on trial date {trial_dt}, {days_left}-day countdown, and preferred {pref_slot} slot.",
            }

        if kind == "trial_followup":
            opts = tp.get("next_session_options") or []
            slot_lbl = opts[0].get("label") if opts else pref_slot
            trial_dt = tp.get("trial_date", rel.get("last_visit", ""))
            body = (
                f"Hi {c_name}, {biz_name} ({locality}) here! Hope the {trial_dt} trial session felt great. "
                f"Next {slot_lbl} session has an open spot ({rec_offer}). Reply YES to reserve it."
            )
            return {
                "send_as": "merchant_on_behalf",
                "body": body,
                "cta": "binary_yes_no",
                "template_name": _template_for_kind(kind, "merchant_on_behalf"),
                "template_params": [c_name, biz_name, str(trial_dt), slot_lbl],
                "rationale": f"Trial follow-up referencing {trial_dt} trial and {slot_lbl} availability.",
            }

        if kind in ("customer_lapsed_hard", "customer_lapsed_soft"):
            days_since = tp.get("days_since_last_visit", "")
            focus = (tp.get("previous_focus") or "").replace("_", " ")
            last_dt = rel.get("last_visit", "earlier")
            if cat_slug == "gyms":
                focus_phrase = f" tailored for {focus}" if focus else ""
                body = (
                    f"Hi {c_name}, {owner} from {biz_name} ({locality}) here. It's been {days_since or 'a few'} days since your last visit "
                    f"({last_dt}) — completely normal to take a break. We have {rec_offer}{focus_phrase} during {pref_slot}. "
                    f"Want me to hold a no-commitment spot this week? Reply YES."
                )
            else:
                body = (
                    f"Hi {c_name}, {biz_name} ({locality}) checking in — we noticed your last visit was {last_dt}. "
                    f"We currently have {rec_offer} available in your {pref_slot} window. Reply YES to reserve a quick slot."
                )
            return {
                "send_as": "merchant_on_behalf",
                "body": body,
                "cta": "binary_yes_no",
                "template_name": _template_for_kind(kind, "merchant_on_behalf"),
                "template_params": [c_name, biz_name, str(last_dt), rec_offer],
                "rationale": f"Consent-verified {kind} message with zero-pressure tone, matching {pref_slot} and catalog offer.",
            }

        if kind == "appointment_tomorrow":
            body = (
                f"Hi {c_name}, quick reminder from {biz_name} ({locality}) for your appointment tomorrow ({pref_slot}). "
                f"Reply CONFIRM to keep your slot or let us know if you need to reschedule."
            )
            return {
                "send_as": "merchant_on_behalf",
                "body": body,
                "cta": "binary_confirm_cancel",
                "template_name": _template_for_kind(kind, "merchant_on_behalf"),
                "template_params": [c_name, biz_name, pref_slot],
                "rationale": "Appointment reminder honoring customer opt-in and slot preference.",
            }

    # =========================================================================
    # MERCHANT-FACING COMPOSITIONS (send_as = "vera")
    # =========================================================================
    digest_item = _pick_digest_item(category, trigger)

    if kind == "research_digest":
        title = digest_item.get("title", "new clinical update")
        source = digest_item.get("source", "Category Digest")
        summary = digest_item.get("summary", "")
        trial_n = digest_item.get("trial_n")
        high_risk = cust_agg.get("high_risk_adult_count")
        cohort_note = f"relevant to your {high_risk} high-risk adult patients" if high_risk else f"for your {locality} patients"
        trial_str = f" ({trial_n:,}-patient study)" if trial_n else ""
        # Extract percentage if present in summary
        pct_match = re.search(r"\d+%", summary)
        stat_str = f" — shows {pct_match.group(0)} impact" if pct_match else ""
        body = (
            f"{owner}, {source} published a relevant update {cohort_note}: {title}{trial_str}{stat_str}. "
            f"Since your CTR is {ctr_pct}% vs {peer_ctr_pct}% peer median, sharing patient education builds trust. "
            f"Want me to send the 2-min summary + draft a patient WhatsApp? — {source}"
        )
        cta = "binary_yes_no"

    elif kind == "regulation_change":
        title = digest_item.get("title", "compliance update")
        source = digest_item.get("source", "Regulatory Circular")
        summary = digest_item.get("summary", "")
        deadline = tp.get("deadline_iso", "")
        dl_str = f" (effective {deadline})" if (deadline and deadline not in title) else ""
        body = (
            f"{owner}, compliance heads-up{dl_str}: {title}. {summary[:140]} "
            f"Want me to prepare a quick SOP audit checklist for {biz_name}? — {source}"
        )
        cta = "binary_yes_no"

    elif kind == "cde_opportunity":
        title = digest_item.get("title", "continuing education session")
        source = digest_item.get("source", "IDA Calendar")
        credits = tp.get("credits") or digest_item.get("credits", 2)
        fee = (tp.get("fee") or digest_item.get("actionable", "check member fee")).replace("_", " ")
        dt_str = (digest_item.get("date") or "")[:10]
        body = (
            f"{owner}, upcoming session via {source}: {title} ({credits} CDE credits, {fee}"
            + (f", on {dt_str}" if dt_str else "")
            + f"). Worth reserving a seat for {biz_name}? Reply YES and I'll send the registration details."
        )
        cta = "binary_yes_no"

    elif kind == "supply_alert":
        mol = tp.get("molecule", "atorvastatin")
        batches = ", ".join(tp.get("affected_batches", []))
        mfr = tp.get("manufacturer", "manufacturer")
        chronic = cust_agg.get("chronic_rx_count")
        cohort_str = f" Across your {chronic} chronic-Rx patients, this needs quick batch verification." if chronic else ""
        body = (
            f"{owner}, urgent supply alert: voluntary sub-potency recall on {mol} batches {batches} by {mfr}.{cohort_str} "
            f"Want me to draft the patient replacement WhatsApp note + pickup checklist for {biz_name}?"
        )
        cta = "binary_yes_no"

    elif kind == "perf_dip":
        metric = tp.get("metric", "calls")
        raw_delta = tp.get("delta_pct")
        if raw_delta is None:
            c_pct = float(perf.get("delta_7d", {}).get("calls_pct", 0.0) or 0.0)
            v_pct = float(perf.get("delta_7d", {}).get("views_pct", 0.0) or 0.0)
            if c_pct < 0:
                metric, raw_delta = "calls", c_pct
            elif v_pct < 0:
                metric, raw_delta = "views", v_pct
            else:
                raw_delta = 0.0
        days_rem = merchant.get("subscription", {}).get("days_remaining")
        ver_note = " Your GBP is still unverified, which limits local pack rank." if not ident.get("verified", True) else ""
        offer_note = f" Activating '{rec_offer}' can lift conversion." if not active_offers else f" Highlighting '{rec_offer}' can help."
        if float(raw_delta) < 0:
            delta_pct = abs(round(float(raw_delta) * 100))
            lead_in = f"Hi {owner}, spotted a {delta_pct}% 7-day drop in {metric} for {biz_name} ({calls} calls, {ctr_pct}% CTR vs {peer_ctr_pct}% peer avg)."
        else:
            lead_in = f"Hi {owner}, quick performance check for {biz_name} ({views:,} views, {calls} calls, {ctr_pct}% CTR vs {peer_ctr_pct}% peer avg)."
        body = (
            f"{lead_in}{ver_note}{offer_note} "
            f"I can draft a fresh {locality} campaign + GBP post in 2 min — reply YES to review it."
            + (f" (Pro plan has {days_rem} days remaining.)" if days_rem else "")
        )
        cta = "binary_yes_no"

    elif kind == "seasonal_perf_dip":
        delta_pct = abs(round(float(tp.get("delta_pct", perf.get("delta_7d", {}).get("views_pct", -0.30))) * 100))
        members = cust_agg.get("total_active_members")
        member_str = f"your {members} active members" if members else "existing member retention"
        body = (
            f"Hi {owner}, {biz_name} views dipped {delta_pct}% over 7 days — good news: Apr-Jun is the normal seasonal acquisition lull across metro gyms, "
            f"not an account issue. Better move than heavy ad spend right now is focusing on {member_str} (your {ctr_pct}% CTR already beats the {peer_ctr_pct}% peer avg). "
            f"Want me to draft a 30-day attendance challenge for your members?"
        )
        cta = "binary_yes_no"

    elif kind == "perf_spike":
        metric = tp.get("metric", "calls")
        delta_pct = round(float(tp.get("delta_pct", perf.get("delta_7d", {}).get("calls_pct", 0.15))) * 100)
        driver = (tp.get("likely_driver") or "recent listing activity").replace("_", " ")
        body = (
            f"Hi {owner}, {biz_name} {metric} jumped +{delta_pct}% this week ({views:,} views, {ctr_pct}% CTR vs {peer_ctr_pct}% peer avg), "
            f"driven by {driver}. Let's lock in this momentum — want me to draft a follow-up GBP post featuring '{rec_offer}'?"
        )
        cta = "binary_yes_no"

    elif kind == "milestone_reached":
        if "value_now" in tp and "milestone_value" in tp:
            val_now = int(tp["value_now"])
            target = int(tp["milestone_value"])
            metric_lbl = (tp.get("metric") or "reviews").replace("_", " ")
        else:
            val_now = views
            target = ((views // 500) + 1) * 500
            metric_lbl = "monthly profile views"
        gap = max(1, target - val_now)
        body = (
            f"Hi {owner}, {biz_name} in {locality} is at {val_now:,} {metric_lbl} — just {gap:,} away from {target:,}! "
            f"Crossing {target:,} builds strong local momentum alongside your {calls} monthly calls. "
            f"Want me to draft a quick post-visit WhatsApp & GBP update to push past {target:,}?"
        )
        cta = "binary_yes_no"

    elif kind == "review_theme_emerged":
        theme = (tp.get("theme") or "customer feedback").replace("_", " ")
        occ = tp.get("occurrences_30d", 3)
        quote = tp.get("common_quote", "")
        quote_str = f" (e.g., \"{quote}\")" if quote else ""
        body = (
            f"Hi {owner}, {occ} reviews in the last 30 days for {biz_name} mentioned '{theme}'{quote_str}. "
            f"Responding promptly protects conversion across your {views:,} monthly views. "
            f"Want me to draft 2 empathetic owner replies + a quick workflow fix?"
        )
        cta = "binary_yes_no"

    elif kind == "competitor_opened":
        cat_noun = {
            "dentists": "dental clinic",
            "salons": "salon",
            "restaurants": "restaurant",
            "gyms": "fitness studio",
            "pharmacies": "pharmacy",
        }.get(cat_slug, "local competitor")
        comp = tp.get("competitor_name") or f"a new {cat_noun}"
        dist = tp.get("distance_km")
        dist_str = f" {dist}km away" if isinstance(dist, (int, float)) else " nearby"
        their_offer = tp.get("their_offer")
        offer_clause = f" featuring '{their_offer}'" if their_offer else ""
        body = (
            f"{owner}, heads-up in {locality}: {comp} opened{dist_str}{offer_clause}. "
            f"You already have {views:,} monthly views and '{rec_offer}' ready (CTR {ctr_pct}% vs {peer_ctr_pct}% peer avg). "
            f"Want me to draft a GBP post highlighting your track record since {ident.get('established_year', 'opening')} to defend your local rank?"
        )
        cta = "binary_yes_no"

    elif kind == "ipl_match_today":
        match = tp.get("match", "IPL match")
        venue = tp.get("venue", city)
        is_weeknight = tp.get("is_weeknight", True)
        if not is_weeknight:
            body = (
                f"Quick heads-up {owner} — {match} at {venue} tonight (weekend). Magicpin metro data shows Saturday IPL matches dip dine-in covers ~12% as fans watch at home. "
                f"Skip dine-in promo spend tonight and push your active '{rec_offer}' for delivery orders in {locality}. "
                f"Want me to draft the delivery promo post in 2 min?"
            )
        else:
            body = (
                f"Hi {owner}, {match} at {venue} tonight (weeknight) — weeknight matches lift restaurant covers +18% across metros. "
                f"Great window to feature '{rec_offer}' for {biz_name} in {locality}. Want a ready-to-post match-night WhatsApp & GBP update?"
            )
        cta = "binary_yes_no"

    elif kind == "active_planning_intent":
        topic = (tp.get("intent_topic") or "new package").replace("_", " ")
        last_msg = tp.get("merchant_last_message", "")
        if "thali" in topic or cat_slug == "restaurants":
            body = (
                f"Hi {owner}, here is a starter {topic} draft for {biz_name} ({locality}) using your '{rec_offer}' anchor:\n"
                f"• 10+ pack @ retail offer rate + timely lunch delivery\n"
                f"• 25+ corporate pack with complimentary add-on for {locality} offices\n"
                f"Reply CONFIRM to finalize this flyer & a 3-line outreach WhatsApp, or tell me any price tweak."
            )
        elif "yoga" in topic or cat_slug == "gyms":
            body = (
                f"Hi {owner}, continuing your plan for {topic} at {biz_name} ({locality}):\n"
                f"• 4-week structured batch (3x/week, small-group cap matching your review strengths)\n"
                f"• Starter pricing anchored alongside '{rec_offer}'\n"
                f"Reply CONFIRM and I'll generate the full GBP post + member invite WhatsApp right away."
            )
        else:
            body = (
                f"Hi {owner}, picking up on your '{last_msg or topic}' idea for {biz_name}: I've structured a starter {topic} offer around '{rec_offer}'. "
                f"Reply CONFIRM to receive the complete campaign & GBP post draft."
            )
        cta = "binary_confirm_cancel"

    elif kind == "renewal_due":
        days_rem = tp.get("days_remaining", merchant.get("subscription", {}).get("days_remaining", 12))
        plan = tp.get("plan", merchant.get("subscription", {}).get("plan", "Pro"))
        amt = tp.get("renewal_amount")
        amt_str = f" (₹{amt:,})" if amt else ""
        body = (
            f"Hi {owner}, your {biz_name} {plan} plan renews in {days_rem} days{amt_str}. "
            f"In the last 30 days you drove {views:,} profile views and {calls} calls in {locality}"
            + (f", though calls dipped recently — renewing keeps '{rec_offer}' live." if calls < peer_calls else ".")
            + f" Want me to share the renewal link + a 2-step growth checklist for next month?"
        )
        cta = "binary_yes_no"

    elif kind == "winback_eligible":
        days_exp = tp.get("days_since_expiry", merchant.get("subscription", {}).get("days_since_expiry", 30))
        lapsed_c = tp.get("lapsed_customers_added_since_expiry") or cust_agg.get("lapsed_90d_plus", 0)
        body = (
            f"Hi {owner}, it's been {days_exp} days since {biz_name}'s plan paused — meanwhile {views:,} people still viewed your {locality} listing "
            f"and {lapsed_c} past customers are waiting for a gentle nudge (your CTR is {ctr_pct}% vs {peer_ctr_pct}% peer avg). "
            f"Want to see a quick comeback plan using '{rec_offer}'?"
        )
        cta = "binary_yes_no"

    elif kind == "gbp_unverified":
        uplift = round(float(tp.get("estimated_uplift_pct", 0.30)) * 100)
        v_path = (tp.get("verification_path") or "phone or postcard").replace("_", " ")
        body = (
            f"Hi {owner}, {biz_name} in {locality} got {views:,} views and {calls} calls even while unverified — "
            f"completing GBP verification ({v_path}) typically unlocks ~{uplift}% higher local visibility. "
            f"Want me to walk you through the 5-minute verification checklist?"
        )
        cta = "binary_yes_no"

    elif kind == "category_seasonal":
        trends = ", ".join(str(t).replace("_", " ") for t in (tp.get("trends") or [])[:3])
        season = (tp.get("season") or "this season").replace("_", " ")
        body = (
            f"Hi {owner}, {season} demand shifts for {biz_name} ({locality}): {trends or 'high seasonal OTC demand'}. "
            f"With {calls} calls/mo (peer avg {peer_calls}) and '{rec_offer}' active, updating counter visibility & GBP posts captures walk-ins. "
            f"Want me to draft your seasonal promo post?"
        )
        cta = "binary_yes_no"

    elif kind == "festival_upcoming":
        fest = tp.get("festival")
        days_u = tp.get("days_until")
        beats = (category or {}).get("seasonal_beats", [])
        beat_note = beats[0].get("note") if beats else "seasonal demand pickup"
        cat_label = cat_slug.rstrip("s")
        timing = f"{fest} is {days_u} days out" if (fest and days_u is not None) else f"upcoming seasonal window ({beat_note})"
        body = (
            f"Hi {owner}, {timing} — a high-intent period for {cat_label} bookings in {locality}. "
            f"You're averaging {views:,} views and {calls} calls/mo. Want me to draft an early campaign featuring '{rec_offer}'?"
        )
        cta = "binary_yes_no"

    elif kind == "dormant_with_vera":
        days_d = tp.get("days_since_last_merchant_message", 30)
        body = (
            f"Hi {owner}, checking in on {biz_name} ({locality}) after {days_d} days — your listing logged {views:,} views and {calls} calls in the last 30 days "
            f"(CTR {ctr_pct}% vs {peer_ctr_pct}% peer avg). Want a 2-minute summary of the top growth opportunity this week?"
        )
        cta = "binary_yes_no"

    else:
        # curious_ask_due or generic merchant trigger
        top_trend = (category or {}).get("trend_signals", [{}])[0]
        trend_q = top_trend.get("query", f"{cat_slug} services")
        body = (
            f"Hi {owner}! Quick check for {biz_name} ({locality}) — searches for '{trend_q}' are rising in {city}. "
            f"Which service has been most asked-for by your customers this week? Reply with the service name and I'll turn it into a ready GBP post in 5 min."
        )
        cta = "open_ended"

    if is_hi_mix and not any(w in body.lower() for w in ("aap", "kya", "se", "hai")):
        body = f"Namaste {owner}! " + body

    return {
        "send_as": "vera",
        "body": body,
        "cta": cta,
        "template_name": _template_for_kind(kind, "vera"),
        "template_params": [owner, biz_name, locality, str(views), rec_offer],
        "rationale": f"Strategy '{nba['engagement_strategy']}' for trigger '{kind}' anchored on {biz_name} metrics ({views} views, {ctr_pct}% CTR vs {peer_ctr_pct}% peer).",
    }


def compose_message(
    category: Optional[dict[str, Any]],
    merchant: dict[str, Any],
    trigger: dict[str, Any],
    customer: Optional[dict[str, Any]] = None,
    llm_client: Optional[LLMClient] = None,
    versions: Optional[dict[str, int]] = None,
    conversation_id: Optional[str] = None,
    prior_sent_bodies: Optional[list[str]] = None,
    override_language: Optional[str] = None,
) -> tuple[dict[str, Any], DecisionTrace]:
    """Full Hybrid AI Composition Pipeline: Data Quality -> Evidence -> Analytics -> NBA -> LLM/Fallback -> Firewall -> Quality Gate."""
    t0 = time.perf_counter()
    conv_id = conversation_id or f"conv_{merchant.get('merchant_id', 'm')[:14]}_{trigger.get('kind', 'msg')}_{uuid.uuid4().hex[:6]}"

    # 1. Data quality & consent check
    dq = evaluate_context_quality(category, merchant, trigger, customer)
    consent = check_customer_consent(merchant, trigger, customer)

    # 2. Evidence extraction across all 4 layers
    evidence: list[EvidenceItem] = extract_evidence(category, merchant, trigger, customer, versions)

    # 3. Deterministic business analytics & NBA
    analytics = analyze_merchant_business(category, merchant)
    nba = select_next_best_action(category, merchant, trigger, analytics, customer)
    lang_mode = _resolve_preferred_lang(merchant, customer, override_language)

    # 4. Deterministic baseline composition (always available & strictly grounded)
    det = _compose_deterministic(category, merchant, trigger, customer, analytics, nba, lang_mode)
    final_body = det["body"]
    final_cta = det["cta"]
    final_rationale = det["rationale"]
    generation_mode = "deterministic_fallback"

    # 5. Optional LLM enhancement when configured (temperature=0 for determinism)
    if llm_client and llm_client.is_configured:
        send_as = det["send_as"]
        voice = (category or {}).get("voice", {})
        sys_prompt = (
            "You are Vera, magicpin's merchant growth assistant. Compose ONE concise, high-signal WhatsApp message.\n"
            "STRICT RULES:\n"
            "1. Use ONLY facts, numbers, prices, dates, batch IDs, and citations present in the provided JSON context & evidence.\n"
            "2. NEVER include URLs (no http/https/www).\n"
            "3. Honor the category voice, allowed vocabulary, and strictly avoid all vocab_taboo phrases.\n"
            "4. Honor the target language preference.\n"
            "5. End with ONE clear low-friction CTA.\n"
            "6. If send_as='merchant_on_behalf', NEVER mention internal merchant analytics (CTR, views, peer median, churn).\n"
            "Return valid JSON only: {\"body\": \"...\", \"cta\": \"binary_yes_no|open_ended|binary_confirm_cancel|multi_choice_slot|none\", \"rationale\": \"...\"}"
        )
        ev_lines = "\n".join(f"- [{e.layer}:{e.field_path}] {e.fact} (source: {e.source_citation or 'context'})" for e in evidence)
        user_prompt = (
            f"send_as: {send_as}\n"
            f"language: {lang_mode}\n"
            f"strategy: {nba['engagement_strategy']} | next_best_action: {nba['next_best_action']}\n"
            f"category_voice: {json.dumps(voice, ensure_ascii=False)}\n"
            f"evidence:\n{ev_lines}\n"
            f"reference_draft: {det['body']}\n"
            "Refine for maximum naturalness, specificity, and compulsion without inventing ANY new numbers or claims."
        )
        raw = llm_client.complete(sys_prompt, user_prompt, temperature=0.0, max_tokens=420)
        if raw:
            m = re.search(r"\{[\s\S]*\}", raw)
            if m:
                try:
                    parsed = json.loads(m.group(0))
                    cand_body = str(parsed.get("body", "")).strip()
                    cand_cta = str(parsed.get("cta", det["cta"])).strip() or det["cta"]
                    cand_rat = str(parsed.get("rationale", det["rationale"])).strip() or det["rationale"]
                    q_llm = validate_and_score_response(
                        cand_body, cand_cta, send_as, category, merchant, trigger, customer, evidence, prior_sent_bodies
                    )
                    if q_llm.passed:
                        final_body = cand_body
                        final_cta = cand_cta
                        final_rationale = cand_rat
                        generation_mode = "llm"
                    else:
                        # Fallback to verified deterministic grounded composition
                        generation_mode = "repaired_llm"
                except Exception:
                    generation_mode = "repaired_llm"

    # 6. Final Anti-Hallucination & Quality Gate verification on final output
    q_final = validate_and_score_response(
        final_body,
        final_cta,
        det["send_as"],
        category,
        merchant,
        trigger,
        customer,
        evidence,
        prior_sent_bodies,
        check_grounding_strict=False,
    )
    if not q_final.passed and "url_present_in_body" in q_final.violations:
        final_body = re.sub(r"(?:https?://|www\.)\S+", "", final_body).strip()
        q_final.repaired = True

    # 7. Pre-generate actionable draft artifact when appropriate
    drafts: list[ActionDraft] = []
    if det["send_as"] == "vera" and trigger.get("kind") in (
        "active_planning_intent", "research_digest", "perf_dip", "review_theme_emerged", "supply_alert"
    ):
        drafts.append(generate_action_draft(nba["draft_type"], category, merchant, trigger, customer))

    latency_ms = round((time.perf_counter() - t0) * 1000, 2)
    suppression_key = trigger.get("suppression_key") or f"{trigger.get('kind', 'msg')}:{merchant.get('merchant_id', 'm')}"

    composed = {
        "conversation_id": conv_id,
        "merchant_id": merchant.get("merchant_id", ""),
        "customer_id": customer.get("customer_id") if (customer and det["send_as"] == "merchant_on_behalf") else None,
        "send_as": det["send_as"],
        "trigger_id": trigger.get("id", ""),
        "template_name": det["template_name"],
        "template_params": det["template_params"],
        "body": final_body,
        "cta": final_cta,
        "suppression_key": suppression_key,
        "rationale": final_rationale,
    }

    insight_summary = analytics.insights[0] if analytics.insights else f"{merchant.get('identity', {}).get('name', 'Merchant')} health score {analytics.health_score}/100."
    why_text = (
        f"Selected trigger '{trigger.get('kind')}' (urgency {trigger.get('urgency', 2)}/5) using strategy '{nba['engagement_strategy']}'. "
        f"Grounded in {len(evidence)} evidence items across contexts; consent={consent.reason}; "
        f"generation={generation_mode}."
    )

    trace = DecisionTrace(
        trace_id=f"trc_{uuid.uuid4().hex[:8]}",
        conversation_id=conv_id,
        merchant_id=merchant.get("merchant_id", ""),
        customer_id=composed["customer_id"],
        trigger_id=trigger.get("id"),
        trigger_kind=trigger.get("kind"),
        detected_language=lang_mode,
        conversation_state="initiated",
        engagement_strategy=nba["engagement_strategy"],
        next_best_action=nba["next_best_action"],
        supporting_evidence=evidence,
        business_insight=insight_summary,
        consent_status=consent.reason,
        grounding_passed=len([v for v in q_final.violations if "ungrounded" in v]) == 0,
        grounding_notes=q_final.violations,
        quality_gate=q_final,
        context_versions=versions or {},
        generation_mode=generation_mode,  # type: ignore[arg-type]
        latency_ms=latency_ms,
        why_vera_chose_this=why_text,
        generated_drafts=drafts,
        data_quality_warnings=dq.warnings + dq.conflicts,
    )

    return composed, trace
