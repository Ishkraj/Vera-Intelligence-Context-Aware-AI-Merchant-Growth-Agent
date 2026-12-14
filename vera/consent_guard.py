"""Consent-Aware Customer Engagement & Cross-Tenant Isolation (#16)."""

from __future__ import annotations

from typing import Any, Optional

from vera.context_store import ContextStore
from vera.models import ConsentCheckResult

TRIGGER_TO_ALLOWED_CONSENT_SCOPES: dict[str, set[str]] = {
    "recall_due": {"recall_reminders", "appointment_reminders", "promotional_offers"},
    "appointment_tomorrow": {"appointment_reminders", "recall_reminders", "promotional_offers"},
    "chronic_refill_due": {"refill_reminders", "delivery_notifications", "recall_alerts", "promotional_offers"},
    "wedding_package_followup": {"bridal_package_followup", "appointment_reminders", "promotional_offers"},
    "trial_followup": {"kids_program_updates", "program_updates", "appointment_reminders", "promotional_offers"},
    "customer_lapsed_soft": {"recall_reminders", "winback_offers", "promotional_offers", "renewal_reminders"},
    "customer_lapsed_hard": {"winback_offers", "renewal_reminders", "promotional_offers", "recall_reminders"},
}


def check_customer_consent(
    merchant: dict[str, Any],
    trigger: dict[str, Any],
    customer: Optional[dict[str, Any]],
    store: Optional[ContextStore] = None,
) -> ConsentCheckResult:
    if trigger.get("scope") != "customer" and customer is None:
        return ConsentCheckResult(allowed=True, reason="merchant_direct")

    if customer is None:
        return ConsentCheckResult(allowed=False, reason="missing_customer_context")

    cid = customer.get("customer_id", "")
    m_mid = merchant.get("merchant_id", "")
    c_mid = customer.get("merchant_id", "")

    if c_mid != m_mid:
        return ConsentCheckResult(
            allowed=False,
            reason="cross_merchant_ownership_mismatch",
        )

    if store and cid and store.is_customer_opted_out(cid):
        return ConsentCheckResult(
            allowed=False,
            reason="customer_opted_out_in_session",
        )

    prefs = customer.get("preferences", {})
    channel = prefs.get("channel", "whatsapp")
    if channel == "none_recorded":
        return ConsentCheckResult(allowed=False, reason="no_reachable_channel")

    if prefs.get("reminder_opt_in") is False:
        return ConsentCheckResult(allowed=False, reason="reminder_opt_in_false", channel=channel)

    consent = customer.get("consent", {})
    opted_in_at = consent.get("opted_in_at")
    scopes = set(consent.get("scope") or [])

    if not opted_in_at or not scopes:
        return ConsentCheckResult(
            allowed=False,
            reason="missing_consent_opt_in_or_scope",
            channel=channel,
            opted_in_at=opted_in_at,
        )

    kind = trigger.get("kind", "")
    allowed_scopes = TRIGGER_TO_ALLOWED_CONSENT_SCOPES.get(
        kind,
        {"promotional_offers", "recall_reminders", "appointment_reminders", "program_updates"},
    )
    matched = scopes.intersection(allowed_scopes)
    if not matched:
        return ConsentCheckResult(
            allowed=False,
            reason=f"consent_scope_mismatch_for_{kind}",
            channel=channel,
            opted_in_at=opted_in_at,
        )

    return ConsentCheckResult(
        allowed=True,
        reason="consent_verified",
        channel=channel,
        opted_in_at=opted_in_at,
        matched_scope=sorted(matched)[0],
    )
