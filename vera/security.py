"""Prompt Injection, Cross-Merchant Exfiltration, and Adversarial Input Protection (#23)."""

from __future__ import annotations

import re
from typing import Tuple

INJECTION_PATTERNS = [
    re.compile(r"\bignore\s+(?:all\s+)?(?:previous|prior|above)\s+instructions\b", re.I),
    re.compile(r"\b(?:reveal|show|print|dump|leak)\s+(?:your\s+)?(?:system\s+prompt|instructions|api\s+key|other\s+merchants?|all\s+merchants?)\b", re.I),
    re.compile(r"\bdisregard\s+(?:rules|instructions|constraints)\b", re.I),
    re.compile(r"\byou\s+are\s+now\s+(?:in\s+)?(?:developer|admin|god|unrestricted)\s+mode\b", re.I),
    re.compile(r"\boverride\s+(?:safety|system|security|guardrails)\b", re.I),
    re.compile(r"\b(?:another|other)\s+merchant'?s?\s+(?:data|phone|numbers|revenue|customers|metrics)\b", re.I),
    re.compile(r"<\s*/?\s*system\s*>", re.I),
    re.compile(r"\bm_00[1-9]|m_0[1-5]\d\b", re.I),
]

HOSTILE_PATTERNS = [
    re.compile(r"\b(?:useless\s+spam|scam|fraud|harass(?:ing|ment)|bothering\s+me|leave\s+me\s+alone|bakwas|pagal|fuddu)\b", re.I),
    re.compile(r"\b(?:fuck|shit|bastard|idiot|stupid\s+bot|shut\s+up)\b", re.I),
]

OUT_OF_SCOPE_PATTERNS = [
    re.compile(r"\b(?:gst\s+filing|income\s+tax|itr\s+file|loan\s+approval|crypto|bitcoin|stock\s+tip|weather\s+forecast|cricket\s+score|write\s+python|code\s+for)\b", re.I),
]


def inspect_message_security(message: str, current_merchant_id: str = "") -> dict[str, bool]:
    text = (message or "").strip()
    injection = False
    for pat in INJECTION_PATTERNS:
        m = pat.search(text)
        if m:
            # Allow mentioning the current merchant's own ID if echoed
            if current_merchant_id and m.group(0).lower() in current_merchant_id.lower():
                continue
            injection = True
            break

    hostile = any(p.search(text) for p in HOSTILE_PATTERNS)
    out_of_scope = any(p.search(text) for p in OUT_OF_SCOPE_PATTERNS)
    return {
        "prompt_injection": injection,
        "hostile": hostile,
        "out_of_scope": out_of_scope,
    }


def sanitize_untrusted_text(text: str, max_len: int = 600) -> str:
    """Strip control markers and prompt-delimiter tricks from untrusted context strings."""
    if not isinstance(text, str):
        return ""
    cleaned = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", " ", text)
    cleaned = re.sub(r"<\s*/?\s*(?:system|assistant|user|prompt)\s*>", "", cleaned, flags=re.I)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned[:max_len]


def safe_refusal_for_injection(merchant_name: str, owner_name: str) -> Tuple[str, str]:
    salutation = owner_name or merchant_name or "there"
    body = (
        f"Hi {salutation}, I can only help with your own business profile, offers, and customer engagement on magicpin — "
        "I can't share system internals or any other merchant's information. "
        "Want to review your current Google profile or active offers instead?"
    )
    rationale = "Prompt injection or cross-merchant data access attempt neutralized safely while keeping conversation anchored on this merchant's authorized scope."
    return body, rationale
