"""Instant Auto-Reply Detection in English, Hindi, and Hinglish (#07)."""

from __future__ import annotations

import hashlib
import re
from typing import Tuple

AUTO_REPLY_PATTERNS = [
    re.compile(r"\bthank\s+you\s+for\s+contacting\b", re.I),
    re.compile(r"\bthanks\s+for\s+(?:reaching\s+out|messaging|writing|your\s+message)\b", re.I),
    re.compile(r"\bour\s+team\s+will\s+(?:respond|get\s+back|contact\s+you)\s+(?:shortly|soon)\b", re.I),
    re.compile(r"\bwe(?:'re|\s+are)\s+(?:currently\s+)?(?:away|unavailable|closed|busy)\b", re.I),
    re.compile(r"\bautomated\s+(?:assistant|reply|response|message)\b", re.I),
    re.compile(r"\bauto[\s-]?reply\b", re.I),
    re.compile(r"\bout\s+of\s+(?:the\s+)?office\b", re.I),
    re.compile(r"\bwill\s+get\s+back\s+to\s+you\s+(?:as\s+soon\s+as\s+possible|shortly|soon)\b", re.I),
    re.compile(r"\baapki\s+jaankari\s+ke\s+liye\s+.*?shukriya\b", re.I),
    re.compile(r"\bhamari\s+team\s+(?:aapko\s+)?(?:jald|jaldi)\s+(?:sampark|reply|contact)\b", re.I),
    re.compile(r"\bmain\s+ek\s+automated\s+assistant\b", re.I),
    re.compile(r"\bsampark\s+karne\s+ke\s+liye\s+dhanyavaad\b", re.I),
    re.compile(r"\bhum\s+abhi\s+uplabdh\s+nahi\b", re.I),
    re.compile(r"संपर्क\s+करने\s+के\s+लिए\s+धन्यवाद"),
    re.compile(r"हमारी\s+टीम\s+जल्द\s+ही\s+(?:आपसे\s+)?संपर्क\s+करेगी"),
]


def normalize_for_fingerprint(message: str) -> str:
    text = (message or "").lower().strip()
    text = re.sub(r"[^a-z0-9\u0900-\u097f\s]", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def compute_fingerprint(message: str) -> str:
    norm = normalize_for_fingerprint(message)
    return hashlib.sha256(norm.encode("utf-8")).hexdigest()[:16]


def detect_auto_reply(message: str, prior_merchant_messages: list[str] | None = None) -> Tuple[bool, str, str]:
    """Return (is_auto_reply, fingerprint, reason)."""
    text = (message or "").strip()
    fp = compute_fingerprint(text)

    for pat in AUTO_REPLY_PATTERNS:
        if pat.search(text):
            return True, fp, f"matched_canned_pattern:{pat.pattern[:32]}"

    # Exact verbatim repeat of a multi-word message
    if prior_merchant_messages:
        norm_cur = normalize_for_fingerprint(text)
        if len(norm_cur.split()) >= 4:
            repeats = sum(1 for m in prior_merchant_messages if normalize_for_fingerprint(m) == norm_cur)
            if repeats >= 1:
                return True, fp, "verbatim_repeat_fingerprint"

    return False, fp, "not_auto_reply"
