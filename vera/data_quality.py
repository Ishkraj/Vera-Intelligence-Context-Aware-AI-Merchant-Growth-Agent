"""Context Data Quality Engine — validates completeness, conflicts, expired offers, and invalid stats."""

from __future__ import annotations

from typing import Any, Optional

from vera.context_store import parse_iso_dt
from vera.models import DataQualityReport


def evaluate_context_quality(
    category: Optional[dict[str, Any]],
    merchant: Optional[dict[str, Any]],
    trigger: Optional[dict[str, Any]],
    customer: Optional[dict[str, Any]] = None,
    reference_now_iso: Optional[str] = None,
) -> DataQualityReport:
    warnings: list[str] = []
    missing_fields: list[str] = []
    conflicts: list[str] = []
    expired_offers: list[str] = []

    checks = 0
    passed = 0

    # Category checks
    checks += 2
    if not category:
        missing_fields.append("category")
    else:
        passed += 1
        if category.get("voice") and category.get("peer_stats"):
            passed += 1
        else:
            warnings.append("Category missing voice or peer_stats")

    # Merchant checks
    checks += 4
    if not merchant:
        missing_fields.append("merchant")
    else:
        passed += 1
        ident = merchant.get("identity", {})
        if ident.get("name") and ident.get("city"):
            passed += 1
        else:
            missing_fields.append("merchant.identity.name_or_city")

        perf = merchant.get("performance", {})
        if perf:
            views = perf.get("views", 0)
            calls = perf.get("calls", 0)
            ctr = perf.get("ctr", 0)
            if isinstance(views, (int, float)) and views < 0:
                conflicts.append("Negative merchant views count")
            elif isinstance(calls, (int, float)) and calls < 0:
                conflicts.append("Negative merchant calls count")
            elif isinstance(ctr, (int, float)) and not (0.0 <= ctr <= 1.0):
                conflicts.append(f"Invalid CTR value {ctr} outside [0, 1]")
            else:
                passed += 1
        else:
            missing_fields.append("merchant.performance")

        # Check offers for expired offers
        offers = merchant.get("offers", [])
        ref_dt = parse_iso_dt(reference_now_iso)
        for o in offers:
            status = o.get("status", "")
            if status == "expired":
                expired_offers.append(o.get("title", o.get("id", "unknown")))
            elif o.get("ended") and ref_dt:
                ended_dt = parse_iso_dt(o["ended"] + "T23:59:59Z" if len(o["ended"]) == 10 else o["ended"])
                if ended_dt and ended_dt < ref_dt:
                    expired_offers.append(o.get("title", o.get("id", "unknown")))
        passed += 1

        # Cross-check category slug match
        if category and merchant.get("category_slug") and category.get("slug"):
            if merchant["category_slug"] != category["slug"]:
                conflicts.append(
                    f"Merchant category_slug '{merchant['category_slug']}' mismatches Category '{category['slug']}'"
                )

    # Trigger checks
    checks += 2
    if not trigger:
        missing_fields.append("trigger")
    else:
        passed += 1
        if trigger.get("kind") and trigger.get("merchant_id"):
            passed += 1
        else:
            missing_fields.append("trigger.kind_or_merchant_id")

        if merchant and trigger.get("merchant_id") and merchant.get("merchant_id"):
            if trigger["merchant_id"] != merchant["merchant_id"]:
                conflicts.append(
                    f"Trigger merchant_id '{trigger['merchant_id']}' != Merchant '{merchant['merchant_id']}'"
                )

        if trigger.get("scope") == "customer" and not customer:
            warnings.append("Customer-scoped trigger missing CustomerContext")

    # Customer checks
    if customer is not None:
        checks += 2
        if customer.get("merchant_id") and merchant and customer["merchant_id"] != merchant.get("merchant_id"):
            conflicts.append("Customer merchant_id mismatch — cross-merchant isolation triggered")
        else:
            passed += 1
        if customer.get("identity", {}).get("name"):
            passed += 1
        else:
            missing_fields.append("customer.identity.name")

    completeness = round(passed / max(1, checks), 2)
    valid = len(conflicts) == 0 and "merchant" not in missing_fields and "trigger" not in missing_fields
    return DataQualityReport(
        valid=valid,
        warnings=warnings,
        missing_fields=missing_fields,
        conflicts=conflicts,
        expired_offers=expired_offers,
        completeness_score=completeness,
    )
