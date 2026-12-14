"""Official optional conversation_handlers.py interface for multi-turn evaluation."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional

from vera.context_store import ContextStore, utc_now_iso
from vera.conversation_engine import process_reply
from vera.llm_client import LLMClient
from vera.models import ReplyRequest


@dataclass
class ConversationState:
    conversation_id: str
    merchant_id: str
    category: dict[str, Any] = field(default_factory=dict)
    merchant: dict[str, Any] = field(default_factory=dict)
    trigger: dict[str, Any] = field(default_factory=dict)
    customer: Optional[dict[str, Any]] = None
    history: list[dict[str, Any]] = field(default_factory=list)
    turn_number: int = 1
    _store: Optional[ContextStore] = field(default=None, repr=False)


_llm_client = LLMClient()


def respond(state: ConversationState, merchant_message: str) -> dict[str, Any]:
    """Given the conversation state + merchant's latest message, produce the next reply."""
    if state._store is None:
        store = ContextStore()
        if state.category:
            store.push_context("category", state.category.get("slug", "dentists"), 1, state.category, utc_now_iso())
        if state.merchant:
            store.push_context("merchant", state.merchant.get("merchant_id", state.merchant_id), 1, state.merchant, utc_now_iso())
        if state.trigger:
            store.push_context("trigger", state.trigger.get("id", "trg_1"), 1, state.trigger, utc_now_iso())
        if state.customer:
            store.push_context("customer", state.customer.get("customer_id", "cust_1"), 1, state.customer, utc_now_iso())
        conv = store.get_or_create_conversation(
            state.conversation_id,
            merchant_id=state.merchant_id,
            customer_id=state.customer.get("customer_id") if state.customer else None,
            trigger_id=state.trigger.get("id") if state.trigger else None,
        )
        for h in state.history:
            store.append_turn(state.conversation_id, h.get("role", "vera"), h.get("body", ""), h.get("ts", utc_now_iso()))
        state._store = store

    state.turn_number += 1
    res = process_reply(
        state._store,
        ReplyRequest(
            conversation_id=state.conversation_id,
            merchant_id=state.merchant_id,
            customer_id=state.customer.get("customer_id") if state.customer else None,
            from_role="merchant",
            message=merchant_message,
            received_at=utc_now_iso(),
            turn_number=state.turn_number,
        ),
        llm_client=_llm_client,
    )
    out = res.model_dump(exclude_none=True)
    state.history.append({"role": "merchant", "body": merchant_message, "ts": utc_now_iso()})
    if res.body:
        state.history.append({"role": "vera", "body": res.body, "ts": utc_now_iso()})
    return out
