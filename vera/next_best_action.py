"""Next Best Action Engine & Adaptive Engagement Strategy Selector (#05, #13, #14)."""

from __future__ import annotations

from typing import Any, Optional

from vera.models import BusinessAnalyticsReport


STRATEGY_MAP: dict[str, tuple[str, str, str]] = {
    # trigger_kind -> (engagement_strategy, next_best_action, draft_type)
    "research_digest": ("research_authority", "share_abstract_and_patient_draft", "research_summary"),
    "regulation_change": ("compliance_advisory", "compliance_audit_checklist", "profile_plan"),
    "cde_opportunity": ("educational_growth", "reserve_cde_session", "research_summary"),
    "supply_alert": ("urgent_compliance_action", "affected_customer_outreach_draft", "customer_retention"),
    "perf_dip": ("diagnostic_recovery", "launch_service_price_offer_and_gbp_post", "campaign_draft"),
    "seasonal_perf_dip": ("anxiety_reframe_retention", "launch_member_retention_challenge", "campaign_draft"),
    "perf_spike": ("milestone_momentum", "capitalize_with_follow_on_gbp_post", "gbp_post"),
    "milestone_reached": ("milestone_celebration", "review_push_and_milestone_post", "gbp_post"),
    "review_theme_emerged": ("reputation_action", "draft_review_responses_and_ops_fix", "review_response"),
    "competitor_opened": ("competitive_curiosity", "differentiate_with_gbp_offer", "campaign_draft"),
    "ipl_match_today": ("contrarian_operator_insight", "promote_delivery_offer_avoid_bad_promo", "campaign_draft"),
    "festival_upcoming": ("seasonal_planning", "prepare_festival_service_bundle", "campaign_draft"),
    "category_seasonal": ("seasonal_merchandising", "rearrange_shelf_and_gbp_promo", "campaign_draft"),
    "curious_ask_due": ("curiosity_merchant_ask", "turn_top_demand_into_gbp_post", "gbp_post"),
    "active_planning_intent": ("immediate_co_creation", "deliver_tiered_program_draft", "campaign_draft"),
    "renewal_due": ("value_anchored_renewal", "renew_with_roi_recap", "profile_plan"),
    "winback_eligible": ("dormant_value_winback", "reactivate_with_lapsed_recovery", "profile_plan"),
    "dormant_with_vera": ("low_friction_reentry", "quick_profile_pulse_check", "profile_plan"),
    "gbp_unverified": ("visibility_unlock", "complete_gbp_verification", "onboarding_checklist"),
    "recall_due": ("customer_recall_slot_booking", "book_recall_slot", "appointment_reminder"),
    "appointment_tomorrow": ("appointment_confirmation", "confirm_appointment_slot", "appointment_reminder"),
    "customer_lapsed_soft": ("gentle_customer_winback", "send_personalized_recall_offer", "customer_retention"),
    "customer_lapsed_hard": ("no_shame_winback", "send_low_commitment_trial_offer", "customer_retention"),
    "wedding_package_followup": ("milestone_bridal_prep", "book_bridal_skin_prep_slot", "appointment_reminder"),
    "trial_followup": ("trial_to_program_conversion", "book_next_session", "appointment_reminder"),
    "chronic_refill_due": ("trustworthy_refill_service", "confirm_refill_dispatch", "appointment_reminder"),
}


def select_next_best_action(
    category: Optional[dict[str, Any]],
    merchant: dict[str, Any],
    trigger: dict[str, Any],
    analytics: BusinessAnalyticsReport,
    customer: Optional[dict[str, Any]] = None,
) -> dict[str, str]:
    kind = trigger.get("kind", "curious_ask_due")
    strategy, nba, draft_type = STRATEGY_MAP.get(
        kind,
        ("insight_curiosity", "propose_targeted_growth_action", "campaign_draft"),
    )

    # Dynamic override: if merchant is unverified and trigger isn't urgent compliance/recall
    if not merchant.get("identity", {}).get("verified", True) and kind in ("dormant_with_vera", "winback_eligible"):
        strategy = "visibility_unlock"
        nba = "verify_gbp_and_recover_calls"
        draft_type = "onboarding_checklist"

    # Dynamic override: if merchant has no active offers during perf_dip
    if kind == "perf_dip" and analytics.active_offers_count == 0:
        nba = "launch_first_service_price_offer"

    return {
        "engagement_strategy": strategy,
        "next_best_action": nba,
        "draft_type": draft_type,
        "category_tone": (category or {}).get("voice", {}).get("tone", "warm_practical"),
    }
