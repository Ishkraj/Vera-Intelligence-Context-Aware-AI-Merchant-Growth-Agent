"""Pydantic and dataclass models for Vera Intelligence official API and internal decision engine."""

from __future__ import annotations

from typing import Any, Literal, Optional
from pydantic import BaseModel, Field


# =============================================================================
# Official Judge <-> Bot API Schemas
# =============================================================================

class ContextPushRequest(BaseModel):
    scope: str
    context_id: str
    version: int = Field(ge=1)
    payload: dict[str, Any]
    delivered_at: str


class ContextPushResponse(BaseModel):
    accepted: bool
    ack_id: Optional[str] = None
    stored_at: Optional[str] = None
    reason: Optional[str] = None
    current_version: Optional[int] = None
    details: Optional[str] = None


class TickRequest(BaseModel):
    now: str
    available_triggers: list[str] = Field(default_factory=list)


class TickAction(BaseModel):
    conversation_id: str
    merchant_id: str
    customer_id: Optional[str] = None
    send_as: Literal["vera", "merchant_on_behalf"]
    trigger_id: str
    template_name: str
    template_params: list[str]
    body: str
    cta: str
    suppression_key: str
    rationale: str


class TickResponse(BaseModel):
    actions: list[TickAction] = Field(default_factory=list)


class ReplyRequest(BaseModel):
    conversation_id: str
    merchant_id: Optional[str] = None
    customer_id: Optional[str] = None
    from_role: str = "merchant"
    message: str
    received_at: str
    turn_number: int = Field(ge=1)


class ReplyResponse(BaseModel):
    action: Literal["send", "wait", "end"]
    body: Optional[str] = None
    cta: Optional[str] = None
    wait_seconds: Optional[int] = None
    rationale: str


class HealthzResponse(BaseModel):
    status: str = "ok"
    uptime_seconds: int
    contexts_loaded: dict[str, int]


class MetadataResponse(BaseModel):
    team_name: str
    team_members: list[str]
    model: str
    approach: str
    contact_email: str
    version: str
    submitted_at: str


# =============================================================================
# Internal Decision, Evidence, Analytics, Quality & Action Ledger Models
# =============================================================================

class EvidenceItem(BaseModel):
    layer: Literal["category", "merchant", "trigger", "customer"]
    field_path: str
    fact: str
    numeric_values: list[str] = Field(default_factory=list)
    context_version: int = 1
    source_citation: Optional[str] = None


class DataQualityReport(BaseModel):
    valid: bool = True
    warnings: list[str] = Field(default_factory=list)
    missing_fields: list[str] = Field(default_factory=list)
    conflicts: list[str] = Field(default_factory=list)
    expired_offers: list[str] = Field(default_factory=list)
    completeness_score: float = 1.0


class GrowthOpportunity(BaseModel):
    id: str
    title: str
    category: str
    priority: int  # 1-5
    impact_estimate: str
    assumptions: str
    evidence: list[str] = Field(default_factory=list)
    recommended_action_type: str


class BusinessAnalyticsReport(BaseModel):
    merchant_id: str
    category_slug: str
    views_30d: int = 0
    calls_30d: int = 0
    directions_30d: int = 0
    ctr: float = 0.0
    peer_avg_ctr: float = 0.0
    peer_avg_views: float = 0.0
    peer_avg_calls: float = 0.0
    ctr_gap_pct: float = 0.0
    views_vs_peer_pct: float = 0.0
    calls_vs_peer_pct: float = 0.0
    views_delta_7d: float = 0.0
    calls_delta_7d: float = 0.0
    retention_pct: Optional[float] = None
    peer_retention_pct: Optional[float] = None
    active_offers_count: int = 0
    expired_offers_count: int = 0
    negative_review_themes: list[dict[str, Any]] = Field(default_factory=list)
    positive_review_themes: list[dict[str, Any]] = Field(default_factory=list)
    health_score: int = 50
    insights: list[str] = Field(default_factory=list)
    opportunities: list[GrowthOpportunity] = Field(default_factory=list)


class TriggerScore(BaseModel):
    trigger_id: str
    kind: str
    scope: str
    merchant_id: str
    customer_id: Optional[str] = None
    eligible: bool = True
    suppression_reason: Optional[str] = None
    priority_score: float = 0.0
    relevance_score: float = 0.0
    urgency_score: float = 0.0
    evidence_strength: float = 0.0
    actionability_score: float = 0.0
    fatigue_penalty: float = 0.0


class ConsentCheckResult(BaseModel):
    allowed: bool
    reason: str
    channel: Optional[str] = None
    opted_in_at: Optional[str] = None
    matched_scope: Optional[str] = None


class ActionDraft(BaseModel):
    draft_id: str
    merchant_id: str
    customer_id: Optional[str] = None
    draft_type: str  # campaign_draft, gbp_post, review_response, customer_retention, appointment_reminder, research_summary, profile_plan, onboarding_checklist
    title: str
    content: str
    status: Literal["draft_created", "awaiting_approval", "approved", "rejected", "postponed"] = "draft_created"
    execution_note: str = "Draft prepared by Vera Intelligence; external publishing requires merchant confirmation."
    created_at: str


class QualityGateResult(BaseModel):
    passed: bool
    internal_score: dict[str, int] = Field(default_factory=dict)  # internal pre-flight check only, NOT official judge score
    total_internal_score: int = 0
    violations: list[str] = Field(default_factory=list)
    repaired: bool = False
    fallback_used: bool = False


class DecisionTrace(BaseModel):
    trace_id: str
    conversation_id: str
    merchant_id: str
    customer_id: Optional[str] = None
    trigger_id: Optional[str] = None
    trigger_kind: Optional[str] = None
    priority_score: Optional[float] = None
    detected_intent: Optional[str] = None
    detected_language: str = "en"
    conversation_state: str = "initiated"
    engagement_strategy: str = "insight_curiosity"
    next_best_action: str = "engage_merchant"
    supporting_evidence: list[EvidenceItem] = Field(default_factory=list)
    business_insight: str = ""
    consent_status: str = "merchant_direct"
    grounding_passed: bool = True
    grounding_notes: list[str] = Field(default_factory=list)
    quality_gate: Optional[QualityGateResult] = None
    context_versions: dict[str, int] = Field(default_factory=dict)
    generation_mode: Literal["llm", "deterministic_fallback", "repaired_llm"] = "deterministic_fallback"
    latency_ms: float = 0.0
    why_vera_chose_this: str = ""
    generated_drafts: list[ActionDraft] = Field(default_factory=list)
    auto_reply_detected: bool = False
    prompt_injection_flagged: bool = False
    data_quality_warnings: list[str] = Field(default_factory=list)
