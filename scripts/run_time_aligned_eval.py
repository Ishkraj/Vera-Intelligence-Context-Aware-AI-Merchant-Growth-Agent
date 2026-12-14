"""Time-aligned end-to-end evaluation harness aligned to dataset reference epoch (2026-04-26T10:35:00Z)."""

from __future__ import annotations

import copy
import json
import sys
import time
from pathlib import Path

from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from bot import app, official_store  # noqa: E402
from vera.baseline import compare_baseline_vs_vera  # noqa: E402
from vera.dataset_loader import load_test_pairs  # noqa: E402


def main() -> None:
    official_store.teardown()
    client = TestClient(app)
    ds_dir = ROOT / "dataset" / "expanded"

    t0 = time.perf_counter()

    # Phase 1: Warmup
    assert client.get("/v1/healthz").json()["contexts_loaded"] == {"category": 0, "merchant": 0, "customer": 0, "trigger": 0}
    meta = client.get("/v1/metadata").json()

    for f in sorted((ds_dir / "categories").glob("*.json")):
        d = json.loads(f.read_text(encoding="utf-8"))
        assert client.post("/v1/context", json={"scope": "category", "context_id": d["slug"], "version": 1, "payload": d, "delivered_at": "2026-04-26T09:45:00Z"}).status_code == 200
    for f in sorted((ds_dir / "merchants").glob("*.json")):
        d = json.loads(f.read_text(encoding="utf-8"))
        assert client.post("/v1/context", json={"scope": "merchant", "context_id": d["merchant_id"], "version": 1, "payload": d, "delivered_at": "2026-04-26T09:45:30Z"}).status_code == 200
    for f in sorted((ds_dir / "customers").glob("*.json")):
        d = json.loads(f.read_text(encoding="utf-8"))
        assert client.post("/v1/context", json={"scope": "customer", "context_id": d["customer_id"], "version": 1, "payload": d, "delivered_at": "2026-04-26T09:46:00Z"}).status_code == 200

    hz = client.get("/v1/healthz").json()
    assert hz["contexts_loaded"] == {"category": 5, "merchant": 50, "customer": 200, "trigger": 0}

    # Phase 2: Push triggers & tick at reference epoch 2026-04-26T10:35:00Z
    trigger_ids = []
    for f in sorted((ds_dir / "triggers").glob("*.json")):
        t = json.loads(f.read_text(encoding="utf-8"))
        assert client.post("/v1/context", json={"scope": "trigger", "context_id": t["id"], "version": 1, "payload": t, "delivered_at": "2026-04-26T10:30:00Z"}).status_code == 200
        trigger_ids.append(t["id"])

    tick_latencies = []
    total_actions = 0
    for i in range(0, len(trigger_ids), 10):
        batch = trigger_ids[i:i + 10]
        ts = time.perf_counter()
        r = client.post("/v1/tick", json={"now": "2026-04-26T10:35:00Z", "available_triggers": batch})
        tick_latencies.append((time.perf_counter() - ts) * 1000)
        assert r.status_code == 200
        total_actions += len(r.json()["actions"])

    # Phase 3: Adaptive Context Injection
    dent = json.loads((ds_dir / "categories" / "dentists.json").read_text(encoding="utf-8"))
    dent_v2 = copy.deepcopy(dent)
    dent_v2["digest"].insert(0, {
        "id": "d_eval_injected",
        "kind": "compliance",
        "title": "DCI Digital Radiography Calibration Update 2026",
        "source": "DCI Advisory May 2026",
        "summary": "Annual sensor calibration log recommended.",
    })
    assert client.post("/v1/context", json={"scope": "category", "context_id": "dentists", "version": 2, "payload": dent_v2, "delivered_at": "2026-04-26T10:50:00Z"}).status_code == 200
    inj_trg = {
        "id": "trg_eval_injected",
        "scope": "merchant",
        "kind": "regulation_change",
        "source": "external",
        "merchant_id": "m_001_drmeera_dentist_delhi",
        "customer_id": None,
        "payload": {"category": "dentists", "top_item_id": "d_eval_injected"},
        "urgency": 4,
        "suppression_key": "eval:injected:2026",
        "expires_at": "2026-12-31T00:00:00Z",
    }
    assert client.post("/v1/context", json={"scope": "trigger", "context_id": "trg_eval_injected", "version": 1, "payload": inj_trg, "delivered_at": "2026-04-26T10:51:00Z"}).status_code == 200
    r_inj = client.post("/v1/tick", json={"now": "2026-04-26T10:52:00Z", "available_triggers": ["trg_eval_injected"]}).json()
    assert len(r_inj["actions"]) == 1 and "DCI Advisory May 2026" in r_inj["actions"][0]["body"]

    # Phase 4: Replays (Auto-reply, Intent transition, Hostile + GST curveball)
    rep_latencies = []
    for i, msg in enumerate(["Thank you for contacting us! Our team will respond shortly."] * 3, start=2):
        ts = time.perf_counter()
        rr = client.post("/v1/reply", json={"conversation_id": f"rep_auto_{i}", "merchant_id": "m_002_bharat_dentist_mumbai", "from_role": "merchant", "message": msg, "received_at": "2026-04-26T11:00:00Z", "turn_number": i}).json()
        rep_latencies.append((time.perf_counter() - ts) * 1000)
    assert rr["action"] == "end"

    r_int = client.post("/v1/reply", json={"conversation_id": "rep_intent", "merchant_id": "m_001_drmeera_dentist_delhi", "from_role": "merchant", "message": "Ok lets do it. Whats next?", "received_at": "2026-04-26T11:05:00Z", "turn_number": 2}).json()
    assert r_int["action"] == "send" and "draft" in r_int["body"].lower()

    r_gst = client.post("/v1/reply", json={"conversation_id": "rep_hos", "merchant_id": "m_003_studio11_salon_hyderabad", "from_role": "merchant", "message": "Can you help me file my GST?", "received_at": "2026-04-26T11:10:00Z", "turn_number": 2}).json()
    assert r_gst["action"] == "send"

    r_hos = client.post("/v1/reply", json={"conversation_id": "rep_hos", "merchant_id": "m_003_studio11_salon_hyderabad", "from_role": "merchant", "message": "Stop messaging me. This is useless spam.", "received_at": "2026-04-26T11:12:00Z", "turn_number": 3}).json()
    assert r_hos["action"] == "end"

    # Baseline vs Vera comparison on all 30 canonical pairs
    pairs_raw = load_test_pairs(ds_dir)
    eval_tuples = []
    for p in pairs_raw:
        mer = official_store.get_payload("merchant", p["merchant_id"])
        trg = official_store.get_payload("trigger", p["trigger_id"])
        cat = official_store.get_payload("category", mer["category_slug"])
        cust = official_store.get_payload("customer", p["customer_id"]) if p.get("customer_id") else None
        eval_tuples.append((cat, mer, trg, cust))
    comp = compare_baseline_vs_vera(eval_tuples)

    client.post("/v1/teardown")
    elapsed = round((time.perf_counter() - t0) * 1000, 1)

    report = {
        "bot_model": meta["model"],
        "warmup_counts": hz["contexts_loaded"],
        "triggers_evaluated": len(trigger_ids),
        "proactive_actions_emitted": total_actions,
        "avg_tick_latency_ms": round(sum(tick_latencies) / len(tick_latencies), 2),
        "avg_reply_latency_ms": round(sum(rep_latencies) / len(rep_latencies), 2),
        "adaptive_injection_passed": True,
        "replays_passed": ["auto_reply_hell", "intent_transition", "hostile_and_curveball"],
        "baseline_vs_vera_30_pairs": {
            "baseline_avg": comp["baseline_avg"],
            "vera_avg": comp["vera_avg"],
        },
        "total_harness_ms": elapsed,
    }
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
