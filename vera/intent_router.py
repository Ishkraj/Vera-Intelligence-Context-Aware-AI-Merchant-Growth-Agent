"""Intent-to-Action Routing & Per-Turn Multilingual Language Detection (#08, #15)."""

from __future__ import annotations

import re
from typing import Optional

from vera.security import inspect_message_security

STOP_PATTERNS = [
    re.compile(r"^\s*(?:stop|unsubscribe|opt\s*out|cancel|end|quit)\s*[.!]*\s*$", re.I),
    re.compile(r"\b(?:stop\s+messaging|do\s+not\s+message|don'?t\s+message|mat\s+bhejo|band\s+karo|remove\s+my\s+number)\b", re.I),
    re.compile(r"\b(?:not\s+interested|no\s+thanks|nahi\s+chahiye|koi\s+zaroorat\s+nahi)\b", re.I),
]

ACCEPT_PATTERNS = [
    re.compile(r"^\s*(?:yes|yeah|yep|yup|ok|okay|sure|haan|han|hanji|ji|theek\s+hai|chalega|done|confirm)\b", re.I),
    re.compile(r"\b(?:let'?s\s+do\s+it|lets\s+do\s+it|go\s+ahead|proceed|send\s+(?:me|it|the)|draft\s+(?:it|the)|please\s+(?:send|update|draft|do)|what'?s\s+next|whats\s+next)\b", re.I),
    re.compile(r"\b(?:mujhe\s+.*judrna|want\s+to\s+join|sign\s+me\s+up|bhej\s+do|bhejo|kar\s+do|bana\s+do|ready\s+hoon)\b", re.I),
]

WAIT_PATTERNS = [
    re.compile(r"\b(?:busy|later|call\s+me\s+later|tomorrow|next\s+week|baad\s+mein|abhi\s+time\s+nahi|kal\s+baat)\b", re.I),
]

MODIFY_PATTERNS = [
    re.compile(r"\b(?:change|modify|instead|make\s+it|focus\s+on|price\s+to|hindi\s+mein|english\s+mein|hinglish)\b", re.I),
]

SLOT_PATTERNS = [
    re.compile(r"^\s*[12]\s*$"),
    re.compile(r"\b(?:slot\s*[12]|reply\s*[12]|wed(?:nesday)?|thu(?:rsday)?|sat(?:urday)?|6\s*pm|5\s*pm|8\s*am)\b", re.I),
]

HINDI_DEVANAGARI_RE = re.compile(r"[\u0900-\u097f]")
HINGLISH_MARKERS = re.compile(
    r"\b(?:aap|aapka|aapke|hain|hai|nahi|karo|bhejo|chahiye|theek|haan|hanji|shukriya|dhanyavaad|kaise|kya|kitna|abhi|baad|kal|mein|se|aur|bhi|chalega|samajh|bol\s+rahi)\b",
    re.I,
)


def detect_language(message: str, default_lang: str = "en") -> str:
    text = (message or "").strip()
    if not text:
        return default_lang
    if HINDI_DEVANAGARI_RE.search(text):
        return "hi"
    hinglish_hits = len(HINGLISH_MARKERS.findall(text))
    if hinglish_hits >= 2:
        return "hi-en mix"
    if hinglish_hits == 1 and len(text.split()) <= 6:
        return "hi-en mix"
    if "hindi" in text.lower() or "hinglish" in text.lower():
        return "hi-en mix"
    if "english" in text.lower():
        return "en"
    return default_lang


def classify_intent(message: str, merchant_id: str = "", customer_mode: bool = False) -> dict[str, object]:
    text = (message or "").strip()
    sec = inspect_message_security(text, merchant_id)

    if sec["prompt_injection"]:
        return {"intent": "prompt_injection", "confidence": 0.98, "security": sec}

    if any(p.search(text) for p in STOP_PATTERNS):
        return {"intent": "stop_opt_out", "confidence": 0.96, "security": sec}

    if sec["hostile"]:
        return {"intent": "hostile", "confidence": 0.95, "security": sec}

    if sec["out_of_scope"]:
        return {"intent": "out_of_scope", "confidence": 0.92, "security": sec}

    if any(p.search(text) for p in WAIT_PATTERNS):
        return {"intent": "wait_postpone", "confidence": 0.90, "security": sec}

    if customer_mode and any(p.search(text) for p in SLOT_PATTERNS):
        return {"intent": "slot_selection", "confidence": 0.92, "security": sec}

    has_accept = any(p.search(text) for p in ACCEPT_PATTERNS)
    has_modify = any(p.search(text) for p in MODIFY_PATTERNS)

    if has_accept and not has_modify:
        return {"intent": "explicit_accept", "confidence": 0.94, "security": sec}

    if has_modify:
        return {"intent": "modify_request", "confidence": 0.88, "security": sec}

    if "?" in text or re.search(r"\b(?:how|what|why|when|where|cost|price|kitna|kaise|kya)\b", text, re.I):
        return {"intent": "question", "confidence": 0.85, "security": sec}

    if has_accept:
        return {"intent": "explicit_accept", "confidence": 0.85, "security": sec}

    return {"intent": "ambiguous", "confidence": 0.60, "security": sec}
