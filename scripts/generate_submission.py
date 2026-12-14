"""Generate canonical submission.jsonl using all 30 official test pairs via bot.compose()."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from bot import compose  # noqa: E402
from vera.context_store import ContextStore  # noqa: E402
from vera.dataset_loader import load_dataset_into_store, load_test_pairs  # noqa: E402


def main() -> None:
    ds_dir = ROOT / "dataset" / "expanded"
    store = ContextStore()
    counts = load_dataset_into_store(store, ds_dir)
    pairs = load_test_pairs(ds_dir)
    if len(pairs) != 30:
        raise RuntimeError(f"Expected 30 canonical test pairs, found {len(pairs)}")

    out_path = ROOT / "submission.jsonl"
    rows = []
    for p in pairs:
        trg = store.get_payload("trigger", p["trigger_id"])
        mer = store.get_payload("merchant", p["merchant_id"])
        cat = store.get_payload("category", mer["category_slug"])
        cust = store.get_payload("customer", p["customer_id"]) if p.get("customer_id") else None
        result = compose(cat, mer, trg, cust)
        row = {
            "test_id": p["test_id"],
            "body": result["body"],
            "cta": result["cta"],
            "send_as": result["send_as"],
            "suppression_key": result["suppression_key"],
            "rationale": result["rationale"],
        }
        rows.append(row)

    with out_path.open("w", encoding="utf-8") as fp:
        for r in rows:
            fp.write(json.dumps(r, ensure_ascii=False) + "\n")

    print(f"Loaded {counts}. Generated {len(rows)} rows into {out_path}")


if __name__ == "__main__":
    main()
