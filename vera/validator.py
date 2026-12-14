"""Anti-Hallucination Firewall & Response Quality Gate (#03, #17, #20)."""

from __future__ import annotations

import json
import re
from typing import Any, Optional

from vera.models import EvidenceItem, QualityGateResult

URL_RE = re.compile(r"(?:https?://|www\.)\S+", re.I)
NUM_TOKEN_RE = re.compile(r"(?:₹\s*\d[\d,]*(?:\.\d+)?|\d[\d,]*(?:\.\d+)?\s*%|\b\d[\d,]*(?:\.\d+)?\b)")
TIME_CONTEXT_RE = re.compile(
    r"\b\d+\s*(?:min|mins|minute|minutes|sec|secs|second|seconds|hr|hrs|hour|hours|day|days|week|weeks|month|months|pm|am|st|nd|rd|th)\b",
    re.I,
)
INTERNAL_MERCHANT_LEAK_RE = re.compile(
    r"\b(?:ctr|click[\s-]?through|peer\s+median|profile\s+views|subscription\s+expir|lapsed_180d|customer_aggregate|churn_pct)\b",
    re.I,
)


def _normalize_num(token: str) -> str:
    return re.sub(r"[\s,₹%]", "", token).lstrip("0") or "0"


def _allowed_numbers_from_contexts(
    category: Optional[dict[str, Any]],
    merchant: Optional[dict[str, Any]],
    trigger: Optional[dict[str, Any]],
    customer: Optional[dict[str, Any]],
    evidence: list[EvidenceItem],
) -> set[str]:
    allowed: set[str] = {
        # Safe conversational / slot / time constants
        "1", "2", "3", "4", "5", "6", "7", "8", "9", "10", "12", "15", "20", "24", "30", "48", "60", "90",
    }
    blob = json.dumps(
        {
            "category": category or {},
            "merchant": merchant or {},
            "trigger": trigger or {},
            "customer": customer or {},
        },
        ensure_ascii=False,
    )
    for tok in NUM_TOKEN_RE.findall(blob):
        n = _normalize_num(tok)
        allowed.add(n)
        # Also allow percentage conversion of decimal ratios (e.g., 0.021 -> 2.1, 0.38 -> 38, -0.50 -> 50)
        try:
            f = float(n)
            if 0 < f < 1:
                pct = round(f * 100, 1)
                allowed.add(_normalize_num(str(pct)))
                allowed.add(_normalize_num(str(int(round(pct)))))
        except ValueError:
            pass
    for ev in evidence:
        for nv in ev.numeric_values:
            allowed.add(_normalize_num(nv))
    return allowed


def validate_and_score_response(
    body: str,
    cta: str,
    send_as: str,
    category: Optional[dict[str, Any]],
    merchant: Optional[dict[str, Any]],
    trigger: Optional[dict[str, Any]],
    customer: Optional[dict[str, Any]],
    evidence: list[EvidenceItem],
    prior_sent_bodies: Optional[list[str]] = None,
    check_grounding_strict: bool = True,
) -> QualityGateResult:
    violations: list[str] = []
    text = (body or "").strip()

    if not text or len(text) < 15:
        violations.append("empty_or_too_short_body")

    # 1. No URLs (Meta template rejection prevention)
    if URL_RE.search(text):
        violations.append("url_present_in_body")

    # 2. Anti-repetition
    if prior_sent_bodies:
        norm_text = re.sub(r"\s+", " ", text.lower()).strip()
        for prev in prior_sent_bodies:
            if re.sub(r"\s+", " ", prev.lower()).strip() == norm_text:
                violations.append("verbatim_repetition")
                break

    # 3. Category taboo check
    taboos = (category or {}).get("voice", {}).get("vocab_taboo", [])
    text_lower = text.lower()
    for taboo in taboos:
        clean_taboo = re.sub(r"\s*\([^)]*\)", "", taboo).strip().lower()
        if clean_taboo and clean_taboo in text_lower:
            violations.append(f"category_taboo_used:{clean_taboo}")

    # 4. Customer isolation check (no merchant-only internal metrics exposed to customer)
    if send_as == "merchant_on_behalf":
        if INTERNAL_MERCHANT_LEAK_RE.search(text):
            violations.append("merchant_internal_metrics_exposed_to_customer")

    # 5. Anti-hallucination numeric firewall
    if check_grounding_strict:
        allowed_nums = _allowed_numbers_from_contexts(category, merchant, trigger, customer, evidence)
        # Strip benign time phrases before checking numbers
        scrubbed = TIME_CONTEXT_RE.sub(" ", text)
        for tok in NUM_TOKEN_RE.findall(scrubbed):
            norm = _normalize_num(tok)
            # Ignore 4-digit years like 2026
            if norm in ("2024", "2025", "2026", "2027"):
                continue
            if norm not in allowed_nums:
                violations.append(f"ungrounded_number:{tok}")

    # 6. Anti-pattern checks (generic preamble, multi-CTA, generic discount over service+price)
    if not cta:
        violations.append("missing_cta")
    if text.count("?") > 2:
        violations.append("too_many_questions_dilutes_cta")
    if re.search(r"\b(?:hope\s+you\s+are\s+doing\s+well|reaching\s+out\s+today)\b", text_lower):
        violations.append("generic_preamble")
    if re.search(r"\breply\s+yes\s+for\b.*\bno\s+for\b", text_lower):
        violations.append("multiple_competing_ctas")
    if re.search(r"\bflat\s+\d+%\s+off\b", text_lower) and (category or {}).get("offer_catalog"):
        has_service_price = any(o.get("type") == "service_at_price" for o in category["offer_catalog"])
        if has_service_price:
            violations.append("generic_pct_discount_instead_of_service_price")

    # Internal pre-flight quality heuristic (strictly internal gate, NOT official judge score)
    nums_found = len(set(NUM_TOKEN_RE.findall(text)))
    spec_score = min(10, 4 + nums_found * 2) if nums_found > 0 else 2
    if any(v.startswith("ungrounded") or v == "url_present_in_body" for v in violations):
        spec_score = min(spec_score, 3)

    vocab_allowed = [v.lower() for v in (category or {}).get("voice", {}).get("vocab_allowed", [])]
    vocab_hits = sum(1 for v in vocab_allowed if v.split("(")[0].strip() in text_lower)
    cat_score = 9 if (not any(v.startswith("category_taboo") for v in violations) and "generic_pct_discount_instead_of_service_price" not in violations) else 5
    if vocab_hits > 0:
        cat_score = min(10, cat_score + 1)

    owner = (merchant or {}).get("identity", {}).get("owner_first_name", "")
    biz = (merchant or {}).get("identity", {}).get("name", "")
    loc = (merchant or {}).get("identity", {}).get("locality", "")
    cust_name = (customer or {}).get("identity", {}).get("name", "")
    m_fit = 5
    if send_as == "vera":
        if owner and owner.lower() in text_lower:
            m_fit += 2
        if biz and biz.lower() in text_lower:
            m_fit += 2
        if loc and loc.lower() in text_lower:
            m_fit += 1
    else:
        if cust_name and cust_name.split("(")[0].strip().lower() in text_lower:
            m_fit += 2
        if biz and biz.lower() in text_lower:
            m_fit += 2
        if loc and loc.lower() in text_lower:
            m_fit += 1
    m_fit = min(10, m_fit)

    trig_rel = 5
    if trigger:
        tp = trigger.get("payload", {})
        kind_words = [w for w in trigger.get("kind", "").split("_") if len(w) > 3]
        if any(w in text_lower for w in kind_words) or any(str(v).lower() in text_lower for k, v in tp.items() if isinstance(v, str) and len(v) > 3):
            trig_rel = 9
        elif nums_found >= 2:
            trig_rel = 8
        else:
            trig_rel = 6

    comp_score = 8 if ("?" in text or "reply" in text_lower or "confirm" in text_lower) else 5
    if "generic_preamble" in violations or "multiple_competing_ctas" in violations:
        comp_score = max(3, comp_score - 4)
    elif len(evidence) >= 2 and nums_found >= 2:
        comp_score = min(10, comp_score + 1)

    internal_scores = {
        "specificity": spec_score,
        "category_fit": cat_score,
        "merchant_fit": m_fit,
        "trigger_relevance": trig_rel,
        "engagement_compulsion": comp_score,
    }
    total = sum(internal_scores.values())
    passed = len(violations) == 0 and total >= 34

    return QualityGateResult(
        passed=passed,
        internal_score=internal_scores,
        total_internal_score=total,
        violations=violations,
    )
