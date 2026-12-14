"""Actual Deliverable / Action Draft Generator + Action Ledger (#10, #22)."""

from __future__ import annotations

import uuid
from typing import Any, Optional

from vera.context_store import utc_now_iso
from vera.models import ActionDraft


def generate_action_draft(
    draft_type: str,
    category: Optional[dict[str, Any]],
    merchant: dict[str, Any],
    trigger: Optional[dict[str, Any]] = None,
    customer: Optional[dict[str, Any]] = None,
    focus_topic: Optional[str] = None,
) -> ActionDraft:
    ident = merchant.get("identity", {})
    biz_name = ident.get("name", "Your Business")
    locality = ident.get("locality", "")
    city = ident.get("city", "")
    cat_slug = merchant.get("category_slug", (category or {}).get("slug", "business"))
    active_offers = [o.get("title") for o in merchant.get("offers", []) if o.get("status") == "active" and o.get("title")]
    catalog = (category or {}).get("offer_catalog", [])
    pref_cat = next((o for o in catalog if o.get("type") in ("service_at_price", "free_trial", "free_addon")), catalog[0] if catalog else None)
    primary_offer = active_offers[0] if active_offers else (pref_cat.get("title") if pref_cat else "Special Consultation")
    tp = (trigger or {}).get("payload", {})
    digest = (category or {}).get("digest", [])

    draft_id = f"drf_{uuid.uuid4().hex[:8]}"
    now = utc_now_iso()

    if draft_type == "research_summary":
        top = next((d for d in digest if d.get("id") == tp.get("top_item_id")), digest[0] if digest else {})
        patient_lib = (category or {}).get("patient_content_library", [])
        pc = patient_lib[0] if patient_lib else {}
        title = f"Research Brief & Patient WhatsApp Draft — {top.get('title', 'Category Update')[:48]}"
        content = (
            f"Summary ({top.get('source', 'Category Digest')}): {top.get('summary', 'Clinical insight from digest.')}\n"
            f"Recommended action: {top.get('actionable', 'Review with clinical team.')}\n"
            f"Patient-ready WhatsApp draft:\n"
            f"\"Hi, {biz_name} here — {pc.get('title', 'quick health tip')}. {pc.get('body', primary_offer)[:180]}\""
        )
    elif draft_type == "gbp_post":
        topic = focus_topic or primary_offer
        title = f"Google Business Profile Post Draft — {biz_name}"
        content = (
            f"Headline: {topic} at {biz_name} ({locality})\n"
            f"Body: Looking for reliable {cat_slug} care in {locality}, {city}? "
            f"Visit {biz_name} — currently featuring {topic}. Walk-ins & appointments welcome.\n"
            f"CTA Button: Book / Call Now"
        )
    elif draft_type == "review_response":
        themes = merchant.get("review_themes", [])
        neg = next((t for t in themes if t.get("sentiment") == "neg"), {})
        theme_label = (neg.get("theme") or tp.get("theme") or "service experience").replace("_", " ")
        title = f"Review Response Template — Addressing '{theme_label}'"
        content = (
            f"Thank you for sharing your feedback with {biz_name}. We take concerns around {theme_label} seriously "
            f"and have reviewed our {locality} team's workflow to improve turnaround. Please reach out directly so we can make your next visit seamless."
        )
    elif draft_type == "customer_retention":
        c_name = (customer or {}).get("identity", {}).get("name", "there")
        if trigger and trigger.get("kind") == "supply_alert":
            mol = tp.get("molecule", "medication")
            batches = ", ".join(tp.get("affected_batches", []))
            title = f"Customer Recall Alert Draft ({mol} — {batches})"
            content = (
                f"Namaste from {biz_name}, {locality}. As a precaution, manufacturer {tp.get('manufacturer', '')} "
                f"issued a voluntary replacement notice for {mol} batches {batches}. Please bring your strip for a free batch check & replacement."
            )
        else:
            title = f"Customer Retention WhatsApp Draft — {biz_name}"
            content = (
                f"Hi {c_name}, {biz_name} ({locality}) here. We'd love to welcome you back with {primary_offer}. "
                f"Reply YES to reserve a convenient slot this week."
            )
    elif draft_type == "appointment_reminder":
        c_name = (customer or {}).get("identity", {}).get("name", "Guest")
        title = f"Appointment / Recall Reminder — {c_name}"
        content = (
            f"Hi {c_name}, reminder from {biz_name} ({locality}): your upcoming check-in / {primary_offer} window is open. "
            f"Reply CONFIRM or suggest your preferred time."
        )
    elif draft_type == "onboarding_checklist":
        title = f"GBP Verification & Quick-Start Checklist — {biz_name}"
        content = (
            f"1. Complete GBP verification ({tp.get('verification_path', 'phone/postcard')}) for {biz_name} in {locality}.\n"
            f"2. Activate 1 service+price offer (recommended: {primary_offer}).\n"
            f"3. Publish 1 weekly Google Post highlighting hours & locality."
        )
    elif draft_type == "profile_plan":
        title = f"Profile & Growth Recovery Plan — {biz_name}"
        content = (
            f"Priority 1: Keep offer '{primary_offer}' prominent on magicpin & GBP.\n"
            f"Priority 2: Post weekly updates tailored to {locality}, {city}.\n"
            f"Priority 3: Follow up with lapsed customers via consent-verified WhatsApp reminders."
        )
    else:
        # campaign_draft
        topic = focus_topic or primary_offer
        title = f"Campaign Draft — {topic} ({biz_name})"
        content = (
            f"Campaign Name: {locality} {topic} Push\n"
            f"Target Audience: Local {city} customers near {locality}\n"
            f"Offer Anchor: {topic}\n"
            f"WhatsApp / GBP Copy: Visit {biz_name} in {locality} this week for {topic}. Reply CONFIRM to publish draft."
        )

    return ActionDraft(
        draft_id=draft_id,
        merchant_id=merchant.get("merchant_id", "unknown"),
        customer_id=(customer or {}).get("customer_id"),
        draft_type=draft_type,
        title=title,
        content=content,
        status="awaiting_approval",
        execution_note="Draft prepared by Vera Intelligence; no external message or GBP edit is published until merchant confirms.",
        created_at=now,
    )
