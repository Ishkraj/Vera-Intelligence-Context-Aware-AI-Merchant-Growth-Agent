"""Smart Trigger Prioritization & Engagement Fatigue Engine (#06, #12)."""

from __future__ import annotations

from datetime import timedelta
from typing import Any, Optional

from vera.consent_guard import check_customer_consent
from vera.context_store import ContextStore, parse_iso_dt
from vera.models import TriggerScore


def score_and_rank_triggers(
    store: ContextStore,
    now_iso: str,
    candidate_trigger_ids: list[str],
    cooldown_minutes: int = 30,
) -> list[TriggerScore]:
    now_dt = parse_iso_dt(now_iso)
    scored: list[TriggerScore] = []

    for tid in candidate_trigger_ids:
        trg = store.get_payload("trigger", tid)
        if not trg:
            scored.append(
                TriggerScore(
                    trigger_id=tid,
                    kind="unknown",
                    scope="merchant",
                    merchant_id="",
                    eligible=False,
                    suppression_reason="trigger_not_found",
                )
            )
            continue

        mid = trg.get("merchant_id", "")
        cid = trg.get("customer_id")
        kind = trg.get("kind", "")
        scope = trg.get("scope", "merchant")
        urgency = int(trg.get("urgency", 2) or 2)
        suppression_key = trg.get("suppression_key", "")

        merchant = store.get_payload("merchant", mid)
        if not merchant:
            scored.append(
                TriggerScore(
                    trigger_id=tid,
                    kind=kind,
                    scope=scope,
                    merchant_id=mid,
                    customer_id=cid,
                    eligible=False,
                    suppression_reason="merchant_not_found",
                )
            )
            continue

        cat_slug = merchant.get("category_slug", "")
        category = store.get_payload("category", cat_slug)
        if not category:
            scored.append(
                TriggerScore(
                    trigger_id=tid,
                    kind=kind,
                    scope=scope,
                    merchant_id=mid,
                    customer_id=cid,
                    eligible=False,
                    suppression_reason="category_not_found",
                )
            )
            continue

        # 1. Expiry check against simulated now
        exp_dt = parse_iso_dt(trg.get("expires_at"))
        if now_dt and exp_dt and exp_dt < now_dt:
            scored.append(
                TriggerScore(
                    trigger_id=tid,
                    kind=kind,
                    scope=scope,
                    merchant_id=mid,
                    customer_id=cid,
                    eligible=False,
                    suppression_reason=f"expired_at_{trg.get('expires_at')}",
                )
            )
            continue

        # 2. Duplicate suppression_key check
        if suppression_key and store.is_suppressed(suppression_key):
            scored.append(
                TriggerScore(
                    trigger_id=tid,
                    kind=kind,
                    scope=scope,
                    merchant_id=mid,
                    customer_id=cid,
                    eligible=False,
                    suppression_reason="duplicate_suppression_key",
                )
            )
            continue

        # 3. Merchant opt-out check
        if store.is_merchant_opted_out(mid, now_iso):
            scored.append(
                TriggerScore(
                    trigger_id=tid,
                    kind=kind,
                    scope=scope,
                    merchant_id=mid,
                    customer_id=cid,
                    eligible=False,
                    suppression_reason="merchant_opted_out",
                )
            )
            continue

        # 4. Customer consent & ownership check for customer-scoped triggers
        customer = store.get_payload("customer", cid) if cid else None
        if scope == "customer" or cid:
            consent_res = check_customer_consent(merchant, trg, customer, store)
            if not consent_res.allowed:
                scored.append(
                    TriggerScore(
                        trigger_id=tid,
                        kind=kind,
                        scope=scope,
                        merchant_id=mid,
                        customer_id=cid,
                        eligible=False,
                        suppression_reason=f"consent_blocked:{consent_res.reason}",
                    )
                )
                continue

        # 5. Rejected topic suppression
        rejected = store.get_merchant_rejected_topics(mid)
        if kind in rejected:
            scored.append(
                TriggerScore(
                    trigger_id=tid,
                    kind=kind,
                    scope=scope,
                    merchant_id=mid,
                    customer_id=cid,
                    eligible=False,
                    suppression_reason="topic_previously_rejected",
                )
            )
            continue

        # 6. Engagement fatigue / cooldown check (merchant-facing triggers)
        fatigue_penalty = 0.0
        if scope == "merchant":
            last_ts = store.get_last_proactive_ts(mid)
            last_dt = parse_iso_dt(last_ts)
            if now_dt and last_dt and (now_dt - last_dt) < timedelta(minutes=cooldown_minutes):
                if urgency < 4:
                    scored.append(
                        TriggerScore(
                            trigger_id=tid,
                            kind=kind,
                            scope=scope,
                            merchant_id=mid,
                            customer_id=cid,
                            eligible=False,
                            suppression_reason="merchant_cooldown_active",
                        )
                    )
                    continue
                fatigue_penalty = 1.5

            # Check merchant conversation_history for recent unengaged nudges
            history = merchant.get("conversation_history", [])
            unreplied_streak = 0
            for h in reversed(history):
                if h.get("engagement") == "merchant_no_reply":
                    unreplied_streak += 1
                else:
                    break
            if unreplied_streak >= 3 and urgency < 4:
                scored.append(
                    TriggerScore(
                        trigger_id=tid,
                        kind=kind,
                        scope=scope,
                        merchant_id=mid,
                        customer_id=cid,
                        eligible=False,
                        suppression_reason="fatigue_3_unreplied_nudges",
                    )
                )
                continue
            fatigue_penalty += unreplied_streak * 0.6

        # Compute deterministic priority components
        urgency_score = urgency * 2.0  # 2.0 - 10.0

        # Evidence strength: real payload fields (not placeholder) + digest/perf match
        payload = trg.get("payload", {})
        has_rich_payload = not payload.get("placeholder", False) and len(payload) > 0
        evidence_strength = 4.0 if has_rich_payload else 2.2
        if kind in ("research_digest", "regulation_change", "supply_alert") and category.get("digest"):
            evidence_strength += 1.5
        if merchant.get("performance", {}).get("views", 0) > 0:
            evidence_strength += 0.8

        # Relevance & actionability
        relevance_score = 3.0
        if kind in ("active_planning_intent", "supply_alert", "regulation_change", "recall_due", "chronic_refill_due"):
            relevance_score += 2.0
        if kind in ("perf_dip", "review_theme_emerged", "competitor_opened", "ipl_match_today"):
            relevance_score += 1.5
        if kind == "festival_upcoming" and int(payload.get("days_until", 30) or 30) > 60:
            relevance_score -= 1.0  # Very far out festival has lower immediate urgency

        actionability_score = 3.5 if scope == "customer" or kind in ("active_planning_intent", "supply_alert", "perf_dip", "review_theme_emerged") else 2.5

        total_score = round(
            urgency_score + evidence_strength + relevance_score + actionability_score - fatigue_penalty,
            2,
        )

        scored.append(
            TriggerScore(
                trigger_id=tid,
                kind=kind,
                scope=scope,
                merchant_id=mid,
                customer_id=cid,
                eligible=True,
                priority_score=total_score,
                relevance_score=relevance_score,
                urgency_score=urgency_score,
                evidence_strength=evidence_strength,
                actionability_score=actionability_score,
                fatigue_penalty=fatigue_penalty,
            )
        )

    scored.sort(key=lambda s: (s.eligible, s.priority_score), reverse=True)
    return scored
