"""Thread-safe atomic ContextStore with version-aware cache invalidation and state ledgers."""

from __future__ import annotations

import copy
import threading
import time
from datetime import datetime, timezone
from typing import Any, Optional

from vera.models import ActionDraft, DecisionTrace

VALID_SCOPES = frozenset({"category", "merchant", "customer", "trigger"})


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def parse_iso_dt(value: Optional[str]) -> Optional[datetime]:
    if not value or not isinstance(value, str):
        return None
    v = value.strip()
    if v.endswith("Z"):
        v = v[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(v)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except ValueError:
        return None


class ContextStore:
    """Atomic, concurrency-safe store for 4-layer contexts, caches, conversations, and ledgers."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self.started_at = time.time()
        self._contexts: dict[tuple[str, str], dict[str, Any]] = {}
        self._analytics_cache: dict[str, tuple[tuple[int, int], Any]] = {}  # merchant_id -> ((m_ver, c_ver), report)
        self._conversations: dict[str, dict[str, Any]] = {}
        self._suppressed_keys: dict[str, str] = {}  # suppression_key -> timestamp
        self._suppressed_conversations: set[str] = set()
        self._opted_out_merchants: dict[str, dict[str, Any]] = {}  # merchant_id -> {until_iso, reason}
        self._opted_out_customers: dict[str, dict[str, Any]] = {}  # customer_id -> {until_iso, reason}
        self._merchant_cooldowns: dict[str, str] = {}  # merchant_id -> last_proactive_ts
        self._auto_reply_fingerprints: dict[str, list[dict[str, Any]]] = {}  # merchant_id -> [{fp, conv_id, ts}]
        self._action_ledger: dict[str, ActionDraft] = {}  # draft_id -> ActionDraft
        self._decision_traces: dict[str, list[DecisionTrace]] = {}  # conversation_id -> [DecisionTrace]
        self._cache_invalidations: int = 0

    def push_context(
        self,
        scope: str,
        context_id: str,
        version: int,
        payload: dict[str, Any],
        delivered_at: str,
    ) -> dict[str, Any]:
        if scope not in VALID_SCOPES:
            return {
                "status_code": 400,
                "accepted": False,
                "reason": "invalid_scope",
                "details": f"Scope must be one of {sorted(VALID_SCOPES)}, got '{scope}'",
            }
        if not context_id or not isinstance(payload, dict):
            return {
                "status_code": 400,
                "accepted": False,
                "reason": "invalid_payload",
                "details": "context_id and dict payload are required",
            }

        with self._lock:
            key = (scope, context_id)
            cur = self._contexts.get(key)
            if cur is not None and cur["version"] >= version:
                return {
                    "status_code": 409,
                    "accepted": False,
                    "reason": "stale_version",
                    "current_version": cur["version"],
                }

            stored_at = utc_now_iso()
            # Deep copy payload so external callers cannot mutate stored state
            self._contexts[key] = {
                "scope": scope,
                "context_id": context_id,
                "version": version,
                "payload": copy.deepcopy(payload),
                "delivered_at": delivered_at,
                "stored_at": stored_at,
            }

            # Version-aware cache invalidation and pending-action revalidation
            if cur is not None:
                self._invalidate_dependents(scope, context_id, payload)

            return {
                "status_code": 200,
                "accepted": True,
                "ack_id": f"ack_{context_id}_v{version}",
                "stored_at": stored_at,
            }

    def _invalidate_dependents(self, scope: str, context_id: str, payload: dict[str, Any]) -> None:
        if scope == "merchant":
            if context_id in self._analytics_cache:
                del self._analytics_cache[context_id]
                self._cache_invalidations += 1
        elif scope == "category":
            # Invalidate all merchants belonging to this category
            to_del = []
            for (sc, mid), rec in self._contexts.items():
                if sc == "merchant" and rec["payload"].get("category_slug") == context_id:
                    if mid in self._analytics_cache:
                        to_del.append(mid)
            for mid in to_del:
                del self._analytics_cache[mid]
                self._cache_invalidations += 1
        elif scope == "customer":
            # Check if customer opted out / withdrew consent -> invalidate pending drafts
            prefs = payload.get("preferences", {})
            consent = payload.get("consent", {})
            if prefs.get("reminder_opt_in") is False or not consent.get("scope"):
                for draft in self._action_ledger.values():
                    if draft.customer_id == context_id and draft.status in ("draft_created", "awaiting_approval"):
                        draft.status = "rejected"
                        draft.execution_note = "Cancelled automatically due to customer consent withdrawal."
                self._cache_invalidations += 1

    def get_context(self, scope: str, context_id: str) -> Optional[dict[str, Any]]:
        with self._lock:
            rec = self._contexts.get((scope, context_id))
            if not rec:
                return None
            return copy.deepcopy(rec)

    def get_payload(self, scope: str, context_id: str) -> Optional[dict[str, Any]]:
        rec = self.get_context(scope, context_id)
        return rec["payload"] if rec else None

    def get_version(self, scope: str, context_id: str) -> int:
        with self._lock:
            rec = self._contexts.get((scope, context_id))
            return int(rec["version"]) if rec else 0

    def list_contexts(self, scope: str) -> list[dict[str, Any]]:
        with self._lock:
            return [copy.deepcopy(v) for (sc, _), v in self._contexts.items() if sc == scope]

    def counts(self) -> dict[str, int]:
        with self._lock:
            c = {"category": 0, "merchant": 0, "customer": 0, "trigger": 0}
            for (scope, _), _ in self._contexts.items():
                c[scope] = c.get(scope, 0) + 1
            return c

    def get_cached_analytics(self, merchant_id: str, m_ver: int, c_ver: int) -> Optional[Any]:
        with self._lock:
            entry = self._analytics_cache.get(merchant_id)
            if entry and entry[0] == (m_ver, c_ver):
                return entry[1]
            return None

    def set_cached_analytics(self, merchant_id: str, m_ver: int, c_ver: int, report: Any) -> None:
        with self._lock:
            self._analytics_cache[merchant_id] = ((m_ver, c_ver), report)

    def cache_invalidations_count(self) -> int:
        with self._lock:
            return self._cache_invalidations

    # --- Suppression & Fatigue ---
    def is_suppressed(self, suppression_key: str) -> bool:
        if not suppression_key:
            return False
        with self._lock:
            return suppression_key in self._suppressed_keys

    def mark_suppressed(self, suppression_key: str, ts: str) -> None:
        if not suppression_key:
            return
        with self._lock:
            self._suppressed_keys[suppression_key] = ts

    def is_conversation_ended(self, conversation_id: str) -> bool:
        with self._lock:
            if conversation_id in self._suppressed_conversations:
                return True
            conv = self._conversations.get(conversation_id)
            return bool(conv and conv.get("status") == "ended")

    def mark_conversation_ended(self, conversation_id: str) -> None:
        with self._lock:
            self._suppressed_conversations.add(conversation_id)
            if conversation_id in self._conversations:
                self._conversations[conversation_id]["status"] = "ended"

    def mark_merchant_opted_out(self, merchant_id: str, reason: str, until_iso: Optional[str] = None) -> None:
        with self._lock:
            self._opted_out_merchants[merchant_id] = {
                "reason": reason,
                "until_iso": until_iso,
                "recorded_at": utc_now_iso(),
            }

    def is_merchant_opted_out(self, merchant_id: str, now_iso: Optional[str] = None) -> bool:
        with self._lock:
            rec = self._opted_out_merchants.get(merchant_id)
            if not rec:
                return False
            until_iso = rec.get("until_iso")
            if not until_iso:
                return True
            now_dt = parse_iso_dt(now_iso)
            until_dt = parse_iso_dt(until_iso)
            if now_dt and until_dt:
                return now_dt < until_dt
            return True

    def mark_customer_opted_out(self, customer_id: str, reason: str) -> None:
        with self._lock:
            self._opted_out_customers[customer_id] = {"reason": reason, "recorded_at": utc_now_iso()}

    def is_customer_opted_out(self, customer_id: str) -> bool:
        with self._lock:
            return customer_id in self._opted_out_customers

    def get_last_proactive_ts(self, merchant_id: str) -> Optional[str]:
        with self._lock:
            return self._merchant_cooldowns.get(merchant_id)

    def set_last_proactive_ts(self, merchant_id: str, ts: str) -> None:
        with self._lock:
            self._merchant_cooldowns[merchant_id] = ts

    # --- Auto-Reply Fingerprints ---
    def record_auto_reply(self, merchant_id: str, conversation_id: str, fingerprint: str, ts: str) -> int:
        with self._lock:
            items = self._auto_reply_fingerprints.setdefault(merchant_id, [])
            items.append({"fp": fingerprint, "conv_id": conversation_id, "ts": ts})
            # Count matching fingerprint occurrences for this merchant (handles conv_auto_1..4 too)
            return sum(1 for item in items if item["fp"] == fingerprint)

    # --- Conversations ---
    def get_or_create_conversation(
        self,
        conversation_id: str,
        merchant_id: Optional[str] = None,
        customer_id: Optional[str] = None,
        trigger_id: Optional[str] = None,
        send_as: str = "vera",
    ) -> dict[str, Any]:
        with self._lock:
            conv = self._conversations.get(conversation_id)
            if conv is None:
                conv = {
                    "conversation_id": conversation_id,
                    "merchant_id": merchant_id,
                    "customer_id": customer_id,
                    "trigger_id": trigger_id,
                    "send_as": send_as,
                    "status": "active",
                    "turns": [],
                    "sent_bodies": [],
                    "rejected_topics": [],
                    "accepted_actions": [],
                    "pending_commitments": [],
                    "preferred_language": None,
                    "auto_reply_count": 0,
                    "created_at": utc_now_iso(),
                }
                self._conversations[conversation_id] = conv
            else:
                if merchant_id and not conv.get("merchant_id"):
                    conv["merchant_id"] = merchant_id
                if customer_id and not conv.get("customer_id"):
                    conv["customer_id"] = customer_id
            return conv

    def append_turn(self, conversation_id: str, role: str, body: str, ts: str, metadata: Optional[dict[str, Any]] = None) -> None:
        with self._lock:
            conv = self._conversations.get(conversation_id)
            if not conv:
                return
            conv["turns"].append({
                "role": role,
                "body": body,
                "ts": ts,
                "metadata": metadata or {},
            })
            if role in ("vera", "merchant_on_behalf"):
                conv["sent_bodies"].append(body.strip())

    def get_conversation_snapshot(self, conversation_id: str) -> Optional[dict[str, Any]]:
        with self._lock:
            conv = self._conversations.get(conversation_id)
            return copy.deepcopy(conv) if conv else None

    def get_merchant_rejected_topics(self, merchant_id: str) -> list[str]:
        with self._lock:
            topics: list[str] = []
            for conv in self._conversations.values():
                if conv.get("merchant_id") == merchant_id:
                    topics.extend(conv.get("rejected_topics", []))
            return topics

    # --- Action Ledger & Decision Traces ---
    def save_draft(self, draft: ActionDraft) -> None:
        with self._lock:
            self._action_ledger[draft.draft_id] = draft

    def get_drafts_for_merchant(self, merchant_id: str) -> list[ActionDraft]:
        with self._lock:
            return [copy.deepcopy(d) for d in self._action_ledger.values() if d.merchant_id == merchant_id]

    def update_draft_status(self, draft_id: str, status: str, note: Optional[str] = None) -> Optional[ActionDraft]:
        with self._lock:
            d = self._action_ledger.get(draft_id)
            if not d:
                return None
            d.status = status  # type: ignore[assignment]
            if note:
                d.execution_note = note
            return copy.deepcopy(d)

    def add_trace(self, trace: DecisionTrace) -> None:
        with self._lock:
            self._decision_traces.setdefault(trace.conversation_id, []).append(trace)

    def get_traces(self, conversation_id: str) -> list[DecisionTrace]:
        with self._lock:
            return [copy.deepcopy(t) for t in self._decision_traces.get(conversation_id, [])]

    def get_all_traces(self, limit: int = 50) -> list[DecisionTrace]:
        with self._lock:
            all_t = [t for lst in self._decision_traces.values() for t in lst]
            return [copy.deepcopy(t) for t in all_t[-limit:]]

    def teardown(self) -> dict[str, Any]:
        with self._lock:
            counts_before = self.counts()
            self._contexts.clear()
            self._analytics_cache.clear()
            self._conversations.clear()
            self._suppressed_keys.clear()
            self._suppressed_conversations.clear()
            self._opted_out_merchants.clear()
            self._opted_out_customers.clear()
            self._merchant_cooldowns.clear()
            self._auto_reply_fingerprints.clear()
            self._action_ledger.clear()
            self._decision_traces.clear()
            self._cache_invalidations = 0
            return {"status": "torn_down", "cleared": True, "previous_counts": counts_before}
