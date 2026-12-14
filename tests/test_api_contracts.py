"""Tests for all official API endpoints, schemas, status codes, idempotency, payload limits, and isolation."""

from __future__ import annotations

import copy
import json
from pathlib import Path

from fastapi.testclient import TestClient

from bot import app, compose, official_store

client = TestClient(app)
DS_DIR = Path(__file__).resolve().parent.parent / "dataset"


def _load_dentists():
    return json.loads((DS_DIR / "categories" / "dentists.json").read_text(encoding="utf-8"))


def _load_merchants():
    return json.loads((DS_DIR / "merchants_seed.json").read_text(encoding="utf-8"))["merchants"]


def _load_customers():
    return json.loads((DS_DIR / "customers_seed.json").read_text(encoding="utf-8"))["customers"]


def _load_triggers():
    return json.loads((DS_DIR / "triggers_seed.json").read_text(encoding="utf-8"))["triggers"]


def test_healthz_starts_empty_and_metadata_schema():
    official_store.teardown()
    r = client.get("/v1/healthz")
    assert r.status_code == 200
    data = r.json()
    assert data["status"] == "ok"
    assert data["contexts_loaded"] == {"category": 0, "merchant": 0, "customer": 0, "trigger": 0}

    m = client.get("/v1/metadata")
    assert m.status_code == 200
    md = m.json()
    for field in ("team_name", "team_members", "model", "approach", "contact_email", "version", "submitted_at"):
        assert field in md and md[field]


def test_context_push_versioning_idempotency_and_errors():
    official_store.teardown()
    dentists = _load_dentists()

    # Invalid scope -> 400
    bad = client.post("/v1/context", json={
        "scope": "invalid_scope",
        "context_id": "x",
        "version": 1,
        "payload": {},
        "delivered_at": "2026-04-26T09:45:00Z",
    })
    assert bad.status_code == 400
    assert bad.json()["reason"] == "invalid_scope"

    # Valid v1 -> 200
    ok = client.post("/v1/context", json={
        "scope": "category",
        "context_id": "dentists",
        "version": 1,
        "payload": dentists,
        "delivered_at": "2026-04-26T09:45:00Z",
    })
    assert ok.status_code == 200
    assert ok.json()["accepted"] is True

    # Re-posting same v1 -> 409 stale_version (idempotent no-op)
    dup = client.post("/v1/context", json={
        "scope": "category",
        "context_id": "dentists",
        "version": 1,
        "payload": dentists,
        "delivered_at": "2026-04-26T09:45:00Z",
    })
    assert dup.status_code == 409
    assert dup.json()["reason"] == "stale_version"
    assert dup.json()["current_version"] == 1

    # Bumping to v2 replaces atomically
    v2 = copy.deepcopy(dentists)
    v2["digest"].insert(0, {"id": "d_v2", "kind": "research", "title": "V2 Digest Item", "source": "JIDA V2"})
    ok2 = client.post("/v1/context", json={
        "scope": "category",
        "context_id": "dentists",
        "version": 2,
        "payload": v2,
        "delivered_at": "2026-04-26T10:00:00Z",
    })
    assert ok2.status_code == 200
    assert official_store.get_version("category", "dentists") == 2

    # Payload > 500 KB -> 413
    huge = {"blob": "x" * (510 * 1024)}
    oversize = client.post("/v1/context", json={
        "scope": "category",
        "context_id": "huge",
        "version": 1,
        "payload": huge,
        "delivered_at": "2026-04-26T10:00:00Z",
    })
    assert oversize.status_code == 413
    official_store.teardown()


def test_tick_and_reply_schemas_and_teardown():
    official_store.teardown()
    dentists = _load_dentists()
    meera = _load_merchants()[0]
    trig = _load_triggers()[0]  # trg_001_research_digest_dentists

    client.post("/v1/context", json={"scope": "category", "context_id": "dentists", "version": 1, "payload": dentists, "delivered_at": "2026-04-26T09:45:00Z"})
    client.post("/v1/context", json={"scope": "merchant", "context_id": meera["merchant_id"], "version": 1, "payload": meera, "delivered_at": "2026-04-26T09:45:30Z"})
    client.post("/v1/context", json={"scope": "trigger", "context_id": trig["id"], "version": 1, "payload": trig, "delivered_at": "2026-04-26T10:30:00Z"})

    r_tick = client.post("/v1/tick", json={"now": "2026-04-26T10:35:00Z", "available_triggers": [trig["id"]]})
    assert r_tick.status_code == 200
    actions = r_tick.json()["actions"]
    assert len(actions) == 1
    act = actions[0]
    for req_key in ("conversation_id", "merchant_id", "customer_id", "send_as", "trigger_id", "template_name", "template_params", "body", "cta", "suppression_key", "rationale"):
        assert req_key in act
    assert act["send_as"] == "vera"
    assert "http" not in act["body"].lower()

    # Reply
    r_rep = client.post("/v1/reply", json={
        "conversation_id": act["conversation_id"],
        "merchant_id": meera["merchant_id"],
        "customer_id": None,
        "from_role": "merchant",
        "message": "Yes please send the abstract",
        "received_at": "2026-04-26T10:42:00Z",
        "turn_number": 2,
    })
    assert r_rep.status_code == 200
    rep = r_rep.json()
    assert rep["action"] == "send"
    assert rep["body"]
    assert rep["rationale"]

    # Teardown clears everything
    r_td = client.post("/v1/teardown")
    assert r_td.status_code == 200
    assert r_td.json()["cleared"] is True
    assert client.get("/v1/healthz").json()["contexts_loaded"] == {"category": 0, "merchant": 0, "customer": 0, "trigger": 0}


def test_compose_interface_and_demo_isolation():
    official_store.teardown()
    # Calling lab overview should NOT touch official_store
    r_lab = client.get("/api/lab/overview")
    assert r_lab.status_code == 200
    assert r_lab.json()["counts"]["merchant"] == 50
    assert client.get("/v1/healthz").json()["contexts_loaded"]["merchant"] == 0

    cat = _load_dentists()
    mer = _load_merchants()[0]
    trg = _load_triggers()[0]
    res = compose(cat, mer, trg, None)
    assert set(res.keys()) == {"body", "cta", "send_as", "suppression_key", "rationale"}
    assert "JIDA" in res["body"]
