"""Reproducible Baseline Single-Prompt Chatbot vs Vera Intelligence Comparison (#25)."""

from __future__ import annotations

from typing import Any, Optional

from vera.composer import compose_message
from vera.validator import validate_and_score_response


def compose_naive_baseline(
    category: Optional[dict[str, Any]],
    merchant: dict[str, Any],
    trigger: dict[str, Any],
    customer: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    """Represents a basic single-template/naive chatbot without 4-layer evidence, peer stats, or consent checks."""
    biz = merchant.get("identity", {}).get("name", "Merchant")
    kind = trigger.get("kind", "update").replace("_", " ")
    if customer is not None:
        c_name = customer.get("identity", {}).get("name", "Customer")
        body = (
            f"Hi {c_name}, we have a special Flat 20% OFF offer for you at {biz}! "
            f"Reply YES to book or NO to opt out. Visit https://magicpin.com for more."
        )
        send_as = "merchant_on_behalf"
    else:
        body = (
            f"Hello {biz}, I hope you are doing well! We noticed a new {kind} update for your business. "
            f"You should improve your profile and run a Flat 20% OFF discount to increase your sales! "
            f"Reply YES for X, NO for Y, or MAYBE for Z."
        )
        send_as = "vera"
    return {
        "body": body,
        "cta": "multi_choice",
        "send_as": send_as,
    }


def compare_baseline_vs_vera(
    pairs: list[tuple[dict[str, Any], dict[str, Any], dict[str, Any], Optional[dict[str, Any]]]],
) -> dict[str, Any]:
    results = []
    baseline_totals = {"specificity": 0, "category_fit": 0, "merchant_fit": 0, "trigger_relevance": 0, "engagement_compulsion": 0, "violations": 0}
    vera_totals = {"specificity": 0, "category_fit": 0, "merchant_fit": 0, "trigger_relevance": 0, "engagement_compulsion": 0, "violations": 0}

    for idx, (cat, mer, trg, cust) in enumerate(pairs, start=1):
        base_msg = compose_naive_baseline(cat, mer, trg, cust)
        q_base = validate_and_score_response(
            base_msg["body"], base_msg["cta"], base_msg["send_as"], cat, mer, trg, cust, [], check_grounding_strict=True
        )

        vera_msg, trace = compose_message(cat, mer, trg, cust)
        q_vera = trace.quality_gate

        for dim in ("specificity", "category_fit", "merchant_fit", "trigger_relevance", "engagement_compulsion"):
            baseline_totals[dim] += q_base.internal_score.get(dim, 0)
            vera_totals[dim] += (q_vera.internal_score.get(dim, 0) if q_vera else 0)
        baseline_totals["violations"] += len(q_base.violations)
        vera_totals["violations"] += len(q_vera.violations if q_vera else [])

        results.append({
            "case_index": idx,
            "merchant_id": mer.get("merchant_id"),
            "trigger_kind": trg.get("kind"),
            "baseline_body": base_msg["body"],
            "baseline_internal_score": q_base.total_internal_score,
            "baseline_violations": q_base.violations,
            "vera_body": vera_msg["body"],
            "vera_internal_score": q_vera.total_internal_score if q_vera else 0,
            "vera_violations": q_vera.violations if q_vera else [],
            "evidence_count": len(trace.supporting_evidence),
        })

    n = max(1, len(pairs))
    return {
        "cases_evaluated": len(pairs),
        "note": "Internal pre-flight quality gate comparison (not official judge scores).",
        "baseline_avg": {k: round(v / n, 2) for k, v in baseline_totals.items()},
        "vera_avg": {k: round(v / n, 2) for k, v in vera_totals.items()},
        "samples": results[:6],
    }
