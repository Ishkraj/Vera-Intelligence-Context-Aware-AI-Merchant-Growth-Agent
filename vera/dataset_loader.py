"""Dataset Loader for Demo/Lab isolation and submission generation."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from vera.config import Settings, get_settings
from vera.context_store import ContextStore


def load_dataset_into_store(store: ContextStore, dataset_dir: Path | None = None) -> dict[str, int]:
    settings: Settings = get_settings()
    ds_dir = dataset_dir or settings.dataset_dir
    if not ds_dir.exists():
        ds_dir = settings.seed_dataset_dir

    # Load categories
    cat_dir = ds_dir / "categories"
    if cat_dir.exists():
        for f in sorted(cat_dir.glob("*.json")):
            data = json.loads(f.read_text(encoding="utf-8"))
            slug = data.get("slug", f.stem)
            store.push_context("category", slug, 1, data, "2026-04-26T09:45:00Z")

    # Expanded layout vs seed layout
    if (ds_dir / "merchants").exists():
        for f in sorted((ds_dir / "merchants").glob("*.json")):
            m = json.loads(f.read_text(encoding="utf-8"))
            store.push_context("merchant", m["merchant_id"], 1, m, "2026-04-26T09:45:30Z")
    elif (ds_dir / "merchants_seed.json").exists():
        for m in json.loads((ds_dir / "merchants_seed.json").read_text(encoding="utf-8")).get("merchants", []):
            store.push_context("merchant", m["merchant_id"], 1, m, "2026-04-26T09:45:30Z")

    if (ds_dir / "customers").exists():
        for f in sorted((ds_dir / "customers").glob("*.json")):
            c = json.loads(f.read_text(encoding="utf-8"))
            store.push_context("customer", c["customer_id"], 1, c, "2026-04-26T09:46:00Z")
    elif (ds_dir / "customers_seed.json").exists():
        for c in json.loads((ds_dir / "customers_seed.json").read_text(encoding="utf-8")).get("customers", []):
            store.push_context("customer", c["customer_id"], 1, c, "2026-04-26T09:46:00Z")

    if (ds_dir / "triggers").exists():
        for f in sorted((ds_dir / "triggers").glob("*.json")):
            t = json.loads(f.read_text(encoding="utf-8"))
            store.push_context("trigger", t["id"], 1, t, "2026-04-26T10:00:00Z")
    elif (ds_dir / "triggers_seed.json").exists():
        for t in json.loads((ds_dir / "triggers_seed.json").read_text(encoding="utf-8")).get("triggers", []):
            store.push_context("trigger", t["id"], 1, t, "2026-04-26T10:00:00Z")

    return store.counts()


def load_test_pairs(dataset_dir: Path | None = None) -> list[dict[str, Any]]:
    settings = get_settings()
    ds_dir = dataset_dir or settings.dataset_dir
    tp_path = ds_dir / "test_pairs.json"
    if not tp_path.exists():
        return []
    return json.loads(tp_path.read_text(encoding="utf-8")).get("pairs", [])
