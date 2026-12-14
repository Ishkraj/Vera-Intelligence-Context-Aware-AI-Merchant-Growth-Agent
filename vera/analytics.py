"""Business Performance Intelligence & Opportunity Simulator (#04, #21)."""

from __future__ import annotations

from typing import Any, Optional

from vera.models import BusinessAnalyticsReport, GrowthOpportunity


def analyze_merchant_business(
    category: Optional[dict[str, Any]],
    merchant: dict[str, Any],
) -> BusinessAnalyticsReport:
    merchant_id = merchant.get("merchant_id", "unknown")
    cat_slug = merchant.get("category_slug", (category or {}).get("slug", "unknown"))

    perf = merchant.get("performance", {})
    peer = (category or {}).get("peer_stats", {})

    views = int(perf.get("views", 0) or 0)
    calls = int(perf.get("calls", 0) or 0)
    directions = int(perf.get("directions", 0) or 0)
    ctr = float(perf.get("ctr", 0.0) or 0.0)

    d7 = perf.get("delta_7d", {})
    views_delta_7d = float(d7.get("views_pct", 0.0) or 0.0)
    calls_delta_7d = float(d7.get("calls_pct", 0.0) or 0.0)

    peer_ctr = float(peer.get("avg_ctr", 0.03) or 0.03)
    peer_views = float(peer.get("avg_views_30d", 1500) or 1500)
    peer_calls = float(peer.get("avg_calls_30d", 20) or 20)

    ctr_gap_pct = round(((ctr - peer_ctr) / peer_ctr) * 100, 1) if peer_ctr > 0 else 0.0
    views_vs_peer = round(((views - peer_views) / peer_views) * 100, 1) if peer_views > 0 else 0.0
    calls_vs_peer = round(((calls - peer_calls) / peer_calls) * 100, 1) if peer_calls > 0 else 0.0

    # Retention lookup across vertical keys
    cust_agg = merchant.get("customer_aggregate", {})
    retention_pct = None
    for k in ("retention_6mo_pct", "retention_3mo_pct", "repeat_customer_pct"):
        if k in cust_agg and cust_agg[k] is not None:
            retention_pct = round(float(cust_agg[k]) * 100, 1)
            break
    if retention_pct is None and "monthly_churn_pct" in cust_agg:
        retention_pct = round((1.0 - float(cust_agg["monthly_churn_pct"])) * 100, 1)

    peer_retention_pct = None
    for k in ("retention_6mo_pct", "retention_3mo_pct", "repeat_customer_pct", "retention_30d_pct"):
        if k in peer and peer[k] is not None:
            peer_retention_pct = round(float(peer[k]) * 100, 1)
            break

    offers = merchant.get("offers", [])
    active_offers = [o for o in offers if o.get("status") == "active"]
    expired_offers = [o for o in offers if o.get("status") == "expired"]

    themes = merchant.get("review_themes", [])
    neg_themes = [t for t in themes if t.get("sentiment") == "neg"]
    pos_themes = [t for t in themes if t.get("sentiment") == "pos"]

    # Deterministic health score (0-100)
    score = 55
    if merchant.get("identity", {}).get("verified"):
        score += 10
    else:
        score -= 10
    if ctr >= peer_ctr:
        score += 10
    elif ctr < peer_ctr * 0.75:
        score -= 10
    if calls_delta_7d > 0.05:
        score += 8
    elif calls_delta_7d < -0.20:
        score -= 12
    if active_offers:
        score += 8
    else:
        score -= 8
    if merchant.get("subscription", {}).get("status") == "expired":
        score -= 12
    score = max(10, min(98, score))

    insights: list[str] = []
    opportunities: list[GrowthOpportunity] = []

    # Insight 1: CTR & Missed Engagement Opportunity Simulator
    if views > 0 and ctr < peer_ctr:
        current_clicks = round(views * ctr)
        peer_clicks = round(views * peer_ctr)
        extra_clicks = max(1, peer_clicks - current_clicks)
        insights.append(
            f"CTR is {ctr*100:.1f}% vs {peer_ctr*100:.1f}% peer median ({abs(ctr_gap_pct):.0f}% below peer)."
        )
        opportunities.append(
            GrowthOpportunity(
                id="opp_ctr_optimization",
                title="Close CTR Gap with Service+Price Offer & GBP Posts",
                category=cat_slug,
                priority=4,
                impact_estimate=f"Hypothetical +{extra_clicks} monthly profile clicks if CTR reaches peer median ({peer_ctr*100:.1f}%)",
                assumptions=f"Assumes existing {views:,} monthly views stay constant and CTR improves from {ctr*100:.1f}% to peer median {peer_ctr*100:.1f}% (not a guarantee).",
                evidence=[f"views={views}", f"ctr={ctr*100:.1f}%", f"peer_avg_ctr={peer_ctr*100:.1f}%"],
                recommended_action_type="gbp_post",
            )
        )
    elif ctr >= peer_ctr:
        insights.append(f"CTR ({ctr*100:.1f}%) beats category peer median ({peer_ctr*100:.1f}%).")

    # Insight 2: Unverified GBP
    if not merchant.get("identity", {}).get("verified", True):
        est_views = round(views * 0.30)
        insights.append("Google Business Profile is unverified — limiting search visibility and update propagation.")
        opportunities.append(
            GrowthOpportunity(
                id="opp_gbp_verification",
                title="Complete Google Business Profile Verification",
                category=cat_slug,
                priority=5,
                impact_estimate=f"Hypothetical +{est_views:,} monthly views (directional +30% visibility benchmark)",
                assumptions="Based on standard verified vs unverified GBP visibility delta; requires phone/postcard verification completion.",
                evidence=["verified=false", f"current_views={views}"],
                recommended_action_type="profile_plan",
            )
        )

    # Insight 3: Calls trend
    if calls_delta_7d <= -0.20:
        insights.append(f"7-day calls dropped {abs(calls_delta_7d)*100:.0f}% (30d total: {calls} vs peer {int(peer_calls)}).")
        opportunities.append(
            GrowthOpportunity(
                id="opp_call_recovery",
                title="Recover Inbound Call Volume via Fresh Offer & Post",
                category=cat_slug,
                priority=5,
                impact_estimate=f"Target restoring {max(2, int(peer_calls - calls))} calls/mo toward peer median ({int(peer_calls)})",
                assumptions="Assumes call dip is visibility/offer-driven rather than seasonal closure.",
                evidence=[f"calls_delta_7d={calls_delta_7d*100:.0f}%", f"calls_30d={calls}"],
                recommended_action_type="campaign_draft",
            )
        )

    # Insight 4: Missing active offers
    if not active_offers and category and category.get("offer_catalog"):
        cat_list = category["offer_catalog"]
        top_tpl = next((o for o in cat_list if o.get("type") in ("service_at_price", "free_trial", "free_addon")), cat_list[0])
        insights.append("Zero active service+price offers live on listing.")
        opportunities.append(
            GrowthOpportunity(
                id="opp_launch_offer",
                title=f"Launch High-Converting Offer: {top_tpl.get('title')}",
                category=cat_slug,
                priority=4,
                impact_estimate="Service+price anchor outperforms generic % discounts for local discovery",
                assumptions="Uses category offer_catalog benchmark template; merchant sets final price and capacity.",
                evidence=["active_offers=0", f"catalog_template={top_tpl.get('title')}"],
                recommended_action_type="campaign_draft",
            )
        )

    # Insight 5: Lapsed customers retention simulator
    lapsed = cust_agg.get("lapsed_180d_plus") or cust_agg.get("lapsed_90d_plus") or 0
    if lapsed and int(lapsed) > 0:
        est_reactivated = max(1, round(int(lapsed) * 0.12))
        insights.append(f"{lapsed} lapsed customers in roster ready for consent-gated winback.")
        opportunities.append(
            GrowthOpportunity(
                id="opp_customer_winback",
                title=f"Re-engage {lapsed} Lapsed Customers via WhatsApp Recall",
                category=cat_slug,
                priority=4,
                impact_estimate=f"Hypothetical ~{est_reactivated} returning visits at conservative 12% recall response",
                assumptions="Assumes valid customer WhatsApp opt-in consent and available booking slots (hypothetical model, not guaranteed).",
                evidence=[f"lapsed_count={lapsed}"],
                recommended_action_type="customer_retention",
            )
        )

    # Insight 6: Negative review themes
    for nt in neg_themes[:1]:
        theme_name = nt.get("theme", "service_issue").replace("_", " ")
        occ = nt.get("occurrences_30d", 0)
        insights.append(f"Recurring review feedback: '{theme_name}' mentioned {occ}x in last 30d.")
        opportunities.append(
            GrowthOpportunity(
                id="opp_review_response",
                title=f"Address '{theme_name}' Review Pattern & Publish Response Templates",
                category=cat_slug,
                priority=3,
                impact_estimate=f"Improves trust for {views:,} monthly profile viewers",
                assumptions="Professional owner replies signal responsiveness to prospective customers.",
                evidence=[f"theme={nt.get('theme')}", f"occurrences_30d={occ}"],
                recommended_action_type="review_response",
            )
        )

    # Insight 7: Stale posts
    signals = merchant.get("signals", [])
    for s in signals:
        if s.startswith("stale_posts") or s == "no_recent_post":
            opportunities.append(
                GrowthOpportunity(
                    id="opp_gbp_freshness",
                    title="Refresh Google Business Profile Posts",
                    category=cat_slug,
                    priority=3,
                    impact_estimate="Consistent weekly GBP posts support local search freshness",
                    assumptions="Drafts are ready for 1-click merchant approval.",
                    evidence=[f"signal={s}"],
                    recommended_action_type="gbp_post",
                )
            )
            break

    opportunities.sort(key=lambda o: o.priority, reverse=True)

    return BusinessAnalyticsReport(
        merchant_id=merchant_id,
        category_slug=cat_slug,
        views_30d=views,
        calls_30d=calls,
        directions_30d=directions,
        ctr=ctr,
        peer_avg_ctr=peer_ctr,
        peer_avg_views=peer_views,
        peer_avg_calls=peer_calls,
        ctr_gap_pct=ctr_gap_pct,
        views_vs_peer_pct=views_vs_peer,
        calls_vs_peer_pct=calls_vs_peer,
        views_delta_7d=views_delta_7d,
        calls_delta_7d=calls_delta_7d,
        retention_pct=retention_pct,
        peer_retention_pct=peer_retention_pct,
        active_offers_count=len(active_offers),
        expired_offers_count=len(expired_offers),
        negative_review_themes=neg_themes,
        positive_review_themes=pos_themes,
        health_score=score,
        insights=insights,
        opportunities=opportunities,
    )
