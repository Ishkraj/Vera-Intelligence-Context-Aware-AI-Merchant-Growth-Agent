"""Verify live running Vera Intelligence server (SPA, /v1/* isolation, and /api/lab/* flows)."""

from __future__ import annotations

import json
import sys
import httpx


def main() -> None:
    base = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8080"
    with httpx.Client(base_url=base, timeout=15) as c:
        r_root = c.get("/")
        assert r_root.status_code == 200 and "Vera Intelligence" in r_root.text, "SPA failed"

        ov = c.get("/api/lab/overview").json()
        assert ov["counts"]["merchant"] == 50, f"Expected 50 demo merchants, got {ov['counts']}"

        hz0 = c.get("/v1/healthz").json()
        assert hz0["contexts_loaded"] == {"category": 0, "merchant": 0, "customer": 0, "trigger": 0}, f"Official store leaked: {hz0}"

        p = c.post(
            "/api/lab/playground/proactive",
            json={"merchant_id": "m_001_drmeera_dentist_delhi", "trigger_id": "trg_001_research_digest_dentists"},
        ).json()
        assert p["action"]["body"] and p["trace"]["why_vera_chose_this"]

        rep = c.post(
            "/api/lab/playground/reply",
            json={
                "conversation_id": p["conversation"]["conversation_id"],
                "merchant_id": "m_001_drmeera_dentist_delhi",
                "from_role": "merchant",
                "message": "Ok lets do it. Whats next?",
                "turn_number": 2,
            },
        ).json()
        assert rep["reply"]["action"] == "send" and len(rep["drafts"]) >= 1

        mut = c.post(
            "/api/lab/context-lab/mutate",
            json={"merchant_id": "m_001_drmeera_dentist_delhi", "new_ctr": 0.015, "new_offer": "Teeth Whitening @ ₹1,499"},
        ).json()
        assert mut["cache_invalidations_delta"] >= 1 and mut["versions"]["merchant_version"] >= 2

        ev = c.get("/api/lab/eval-lab/scenarios").json()
        assert ev["passed"] == 11 and ev["total"] == 11

        bl = c.get("/api/lab/eval-lab/baseline-comparison").json()
        assert bl["vera_avg"]["violations"] == 0.0

        c.post("/api/lab/playground/reset")

        summary = {
            "base_url": base,
            "spa_status": r_root.status_code,
            "official_healthz_isolated": hz0["contexts_loaded"],
            "playground_drafts_created": len(rep["drafts"]),
            "context_lab_cache_invalidations": mut["cache_invalidations_delta"],
            "eval_lab_passed": f"{ev['passed']}/{ev['total']}",
            "eval_lab_ms": ev["elapsed_ms"],
            "vera_avg_violations": bl["vera_avg"]["violations"],
        }
        print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
