"""Tests for concurrent requests, LLM provider failures, circuit breaker, and cross-context isolation."""

from __future__ import annotations

import concurrent.futures
import json
from pathlib import Path

from fastapi.testclient import TestClient

from bot import app, official_store
from vera.composer import compose_message
from vera.llm_client import LLMClient

DS_DIR = Path(__file__).resolve().parent.parent / "dataset"


def test_llm_failure_and_circuit_breaker():
    dent = json.loads((DS_DIR / "categories" / "dentists.json").read_text(encoding="utf-8"))
    meera = json.loads((DS_DIR / "merchants_seed.json").read_text(encoding="utf-8"))["merchants"][0]
    trg = json.loads((DS_DIR / "triggers_seed.json").read_text(encoding="utf-8"))["triggers"][0]

    llm = LLMClient()
    llm.settings.llm_api_key = "fake-bad-key"
    llm.settings.llm_max_retries = 0
    # Force _dispatch to raise network error
    def _boom(*args, **kwargs):
        raise TimeoutError("simulated timeout")

    llm._dispatch = _boom  # type: ignore[method-assign]

    # Trigger 3 failures to trip circuit breaker
    for _ in range(3):
        res = llm.complete("sys", "usr")
        assert res is None
    assert llm.breaker.allow_request() is False

    # Compose still succeeds seamlessly via deterministic grounded engine
    msg, trace = compose_message(dent, meera, trg, None, llm_client=llm)
    assert msg["body"]
    assert trace.generation_mode == "deterministic_fallback"
    assert trace.grounding_passed is True


def test_concurrent_api_requests():
    official_store.teardown()
    client = TestClient(app)
    dent = json.loads((DS_DIR / "categories" / "dentists.json").read_text(encoding="utf-8"))
    merchants = json.loads((DS_DIR / "merchants_seed.json").read_text(encoding="utf-8"))["merchants"]

    client.post("/v1/context", json={"scope": "category", "context_id": "dentists", "version": 1, "payload": dent, "delivered_at": "2026-04-26T09:00:00Z"})

    def _push_m(m):
        return client.post("/v1/context", json={"scope": "merchant", "context_id": m["merchant_id"], "version": 1, "payload": m, "delivered_at": "2026-04-26T09:00:00Z"}).status_code

    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as ex:
        codes = list(ex.map(_push_m, merchants))
    assert all(c == 200 for c in codes)
    assert client.get("/v1/healthz").json()["contexts_loaded"]["merchant"] == len(merchants)
    official_store.teardown()
