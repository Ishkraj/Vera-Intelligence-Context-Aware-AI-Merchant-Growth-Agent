"""Evidence Engine — extracts verifiable facts and citations across all 4 context layers."""

from __future__ import annotations

import re
from typing import Any, Optional

from vera.models import EvidenceItem


def _extract_nums(text: str) -> list[str]:
    return re.findall(r"₹?\d[\d,]*(?:\.\d+)?%?", text)


def extract_evidence(
    category: Optional[dict[str, Any]],
    merchant: Optional[dict[str, Any]],
    trigger: Optional[dict[str, Any]],
    customer: Optional[dict[str, Any]] = None,
    versions: Optional[dict[str, int]] = None,
) -> list[EvidenceItem]:
    versions = versions or {}
    items: list[EvidenceItem] = []

    cat_ver = versions.get("category", 1)
    mer_ver = versions.get("merchant", 1)
    trg_ver = versions.get("trigger", 1)
    cust_ver = versions.get("customer", 1)

    # 1. Category Layer
    if category:
        peer = category.get("peer_stats", {})
        if peer:
            avg_ctr = peer.get("avg_ctr")
            avg_views = peer.get("avg_views_30d")
            avg_calls = peer.get("avg_calls_30d")
            avg_rating = peer.get("avg_rating")
            fact = f"Peer benchmark ({peer.get('scope', category.get('slug'))}): avg_views={avg_views}, avg_calls={avg_calls}, avg_ctr={avg_ctr}, avg_rating={avg_rating}"
            items.append(
                EvidenceItem(
                    layer="category",
                    field_path="category.peer_stats",
                    fact=fact,
                    numeric_values=_extract_nums(fact),
                    context_version=cat_ver,
                )
            )

        # Relevant digest items (match trigger payload top_item_id/digest_item_id/alert_id or top 2)
        trg_payload = (trigger or {}).get("payload", {})
        target_digest_id = (
            trg_payload.get("top_item_id")
            or trg_payload.get("digest_item_id")
            or trg_payload.get("alert_id")
        )
        digest = category.get("digest", [])
        matched_digest = [d for d in digest if d.get("id") == target_digest_id] if target_digest_id else []
        if not matched_digest and digest:
            # Match by kind if research/compliance/seasonal
            kind = (trigger or {}).get("kind", "")
            if "research" in kind:
                matched_digest = [d for d in digest if d.get("kind") == "research"][:1]
            elif "regulation" in kind or "compliance" in kind:
                matched_digest = [d for d in digest if d.get("kind") == "compliance"][:1]
            elif "seasonal" in kind:
                matched_digest = [d for d in digest if d.get("kind") == "seasonal"][:1]
            if not matched_digest:
                matched_digest = digest[:1]

        for d in matched_digest:
            fact = f"{d.get('title', '')}. {d.get('summary', '')} Action: {d.get('actionable', '')}".strip()
            if d.get("trial_n"):
                fact += f" (trial_n={d['trial_n']})"
            if d.get("credits"):
                fact += f" ({d['credits']} CDE credits)"
            items.append(
                EvidenceItem(
                    layer="category",
                    field_path=f"category.digest[{d.get('id', '?')}]",
                    fact=fact,
                    numeric_values=_extract_nums(fact),
                    context_version=cat_ver,
                    source_citation=d.get("source"),
                )
            )

        for t in category.get("trend_signals", [])[:2]:
            fact = f"Search trend: '{t.get('query')}' +{int(round(float(t.get('delta_yoy', 0)) * 100))}% YoY (age {t.get('segment_age', 'all')})"
            items.append(
                EvidenceItem(
                    layer="category",
                    field_path="category.trend_signals",
                    fact=fact,
                    numeric_values=_extract_nums(fact),
                    context_version=cat_ver,
                )
            )

    # 2. Merchant Layer
    if merchant:
        ident = merchant.get("identity", {})
        items.append(
            EvidenceItem(
                layer="merchant",
                field_path="merchant.identity",
                fact=f"Business: {ident.get('name')} | Owner: {ident.get('owner_first_name', 'Owner')} | Locality: {ident.get('locality')}, {ident.get('city')} | Verified GBP: {ident.get('verified')}",
                numeric_values=[],
                context_version=mer_ver,
            )
        )

        perf = merchant.get("performance", {})
        if perf:
            d7 = perf.get("delta_7d", {})
            fact = (
                f"30d perf: views={perf.get('views')}, calls={perf.get('calls')}, "
                f"directions={perf.get('directions')}, ctr={perf.get('ctr')} ({round(float(perf.get('ctr', 0))*100, 1)}%), "
                f"leads={perf.get('leads')}; 7d delta views={d7.get('views_pct')}, calls={d7.get('calls_pct')}"
            )
            items.append(
                EvidenceItem(
                    layer="merchant",
                    field_path="merchant.performance",
                    fact=fact,
                    numeric_values=_extract_nums(fact),
                    context_version=mer_ver,
                )
            )

        active_offers = [o.get("title") for o in merchant.get("offers", []) if o.get("status") == "active" and o.get("title")]
        if active_offers:
            fact = f"Active offers: {', '.join(active_offers)}"
            items.append(
                EvidenceItem(
                    layer="merchant",
                    field_path="merchant.offers",
                    fact=fact,
                    numeric_values=_extract_nums(fact),
                    context_version=mer_ver,
                )
            )

        cust_agg = merchant.get("customer_aggregate", {})
        if cust_agg:
            fact = "Customer aggregate: " + ", ".join(f"{k}={v}" for k, v in cust_agg.items())
            items.append(
                EvidenceItem(
                    layer="merchant",
                    field_path="merchant.customer_aggregate",
                    fact=fact,
                    numeric_values=_extract_nums(fact),
                    context_version=mer_ver,
                )
            )

        sub = merchant.get("subscription", {})
        if sub:
            fact = f"Subscription: status={sub.get('status')}, plan={sub.get('plan')}, days_remaining={sub.get('days_remaining')}, days_since_expiry={sub.get('days_since_expiry')}"
            items.append(
                EvidenceItem(
                    layer="merchant",
                    field_path="merchant.subscription",
                    fact=fact,
                    numeric_values=_extract_nums(fact),
                    context_version=mer_ver,
                )
            )

        themes = merchant.get("review_themes", [])
        if themes:
            theme_str = "; ".join(f"{t.get('theme')} ({t.get('sentiment')}, {t.get('occurrences_30d')}x)" for t in themes[:3])
            items.append(
                EvidenceItem(
                    layer="merchant",
                    field_path="merchant.review_themes",
                    fact=f"Review themes (30d): {theme_str}",
                    numeric_values=_extract_nums(theme_str),
                    context_version=mer_ver,
                )
            )

    # 3. Trigger Layer
    if trigger:
        tp = trigger.get("payload", {})
        tp_str = ", ".join(f"{k}={v}" for k, v in tp.items() if k != "placeholder")
        fact = f"Trigger {trigger.get('kind')} ({trigger.get('source')}, urgency={trigger.get('urgency')}): {tp_str}"
        items.append(
            EvidenceItem(
                layer="trigger",
                field_path="trigger.payload",
                fact=fact,
                numeric_values=_extract_nums(fact),
                context_version=trg_ver,
            )
        )

    # 4. Customer Layer
    if customer:
        c_ident = customer.get("identity", {})
        rel = customer.get("relationship", {})
        prefs = customer.get("preferences", {})
        fact = (
            f"Customer {c_ident.get('name')} (state={customer.get('state')}, lang={c_ident.get('language_pref')}): "
            f"visits={rel.get('visits_total')}, last_visit={rel.get('last_visit')}, "
            f"services={rel.get('services_received', [])}, preferred_slots={prefs.get('preferred_slots')}"
        )
        items.append(
            EvidenceItem(
                layer="customer",
                field_path="customer",
                fact=fact,
                numeric_values=_extract_nums(fact),
                context_version=cust_ver,
            )
        )

    return items
