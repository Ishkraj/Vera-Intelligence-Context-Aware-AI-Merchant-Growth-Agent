"""Official bot.py — Vera Intelligence FastAPI Server + compose() interface."""

from __future__ import annotations

import json
import logging
import time
from pathlib import Path
from typing import Any, Optional

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from vera.composer import compose_message
from vera.config import BASE_DIR, get_settings
from vera.context_store import ContextStore
from vera.conversation_engine import process_reply, process_tick
from vera.lab_api import router as lab_router
from vera.llm_client import LLMClient
from vera.models import (
    ContextPushRequest,
    HealthzResponse,
    MetadataResponse,
    ReplyRequest,
    TickRequest,
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s [%(name)s] %(message)s")
logger = logging.getLogger("vera.api")

settings = get_settings()
llm_client = LLMClient(settings)
official_store = ContextStore()

app = FastAPI(
    title="Vera Intelligence — magicpin AI Challenge",
    version=settings.bot_version,
    description="Context-Aware Merchant Growth Agent",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mount isolated Frontend Lab routes (/api/lab/*)
app.include_router(lab_router)


# =============================================================================
# Required compose() interface (§7.1)
# =============================================================================

def compose(
    category: dict[str, Any],
    merchant: dict[str, Any],
    trigger: dict[str, Any],
    customer: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    """
    Inputs are dicts loaded from dataset JSON.
    Returns dict with keys: body, cta, send_as, suppression_key, rationale.
    Deterministic given the same inputs (temperature=0). Completes well under 30s.
    """
    composed, _ = compose_message(
        category=category,
        merchant=merchant,
        trigger=trigger,
        customer=customer,
        llm_client=llm_client,
    )
    return {
        "body": composed["body"],
        "cta": composed["cta"],
        "send_as": composed["send_as"],
        "suppression_key": composed["suppression_key"],
        "rationale": composed["rationale"],
    }


# =============================================================================
# Official Challenge Endpoints (/v1/*)
# =============================================================================

@app.get("/v1/healthz", response_model=HealthzResponse)
async def healthz():
    return HealthzResponse(
        status="ok",
        uptime_seconds=int(time.time() - official_store.started_at),
        contexts_loaded=official_store.counts(),
    )


@app.get("/v1/metadata", response_model=MetadataResponse)
async def metadata():
    return MetadataResponse(
        team_name=settings.team_name,
        team_members=settings.team_members,
        model=llm_client.active_model_label(),
        approach="Hybrid deterministic analytics, 4-layer evidence grounding, anti-hallucination firewall, and context-aware LLM/fallback composer",
        contact_email=settings.contact_email,
        version=settings.bot_version,
        submitted_at="2026-12-14T15:30:00Z",
    )


@app.post("/v1/context")
async def push_context(request: Request, body: ContextPushRequest):
    raw_bytes = await request.body()
    if len(raw_bytes) > settings.max_context_payload_bytes:
        return JSONResponse(
            status_code=413,
            content={
                "accepted": False,
                "reason": "payload_too_large",
                "details": f"Payload exceeds {settings.max_context_payload_bytes} bytes limit",
            },
        )

    res = official_store.push_context(
        scope=body.scope,
        context_id=body.context_id,
        version=body.version,
        payload=body.payload,
        delivered_at=body.delivered_at,
    )
    status_code = res.pop("status_code", 200)
    return JSONResponse(status_code=status_code, content=res)


@app.post("/v1/tick")
async def tick(body: TickRequest):
    res = process_tick(
        store=official_store,
        now_iso=body.now,
        available_triggers=body.available_triggers,
        llm_client=llm_client,
        settings=settings,
    )
    return res.model_dump()


@app.post("/v1/reply")
async def reply(body: ReplyRequest):
    res = process_reply(
        store=official_store,
        req=body,
        llm_client=llm_client,
    )
    return res.model_dump(exclude_none=True)


@app.post("/v1/teardown")
async def teardown():
    result = official_store.teardown()
    logger.info("Official context store torn down cleanly")
    return result


# =============================================================================
# Static Frontend Serving (built Vite React app in frontend/dist)
# =============================================================================

FRONTEND_DIST = BASE_DIR / "frontend" / "dist"
if FRONTEND_DIST.exists():
    assets_dir = FRONTEND_DIST / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

    @app.get("/{full_path:path}")
    async def serve_spa(full_path: str):
        if full_path.startswith("v1/") or full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="Not found")
        target = FRONTEND_DIST / full_path
        if full_path and target.is_file():
            return FileResponse(str(target))
        index_file = FRONTEND_DIST / "index.html"
        if index_file.exists():
            return FileResponse(str(index_file))
        raise HTTPException(status_code=404, detail="Frontend not built")
