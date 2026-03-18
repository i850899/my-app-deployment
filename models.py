"""
Pydantic models for the agent-to-agent negotiation protocol.
All types used across server, client, and scoring modules.
"""
from __future__ import annotations

from enum import Enum
from typing import Any
from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------

class BusinessSize(str, Enum):
    small = "small"
    medium = "medium"
    large = "large"


class LockInRisk(str, Enum):
    low = "low"
    medium = "medium"
    high = "high"


class EvaluationStatus(str, Enum):
    accepted = "accepted"
    rejected = "rejected"
    clarification_needed = "clarification_needed"


# ---------------------------------------------------------------------------
# Intent / Buyer side
# ---------------------------------------------------------------------------

class IntentConstraints(BaseModel):
    max_monthly_price: float
    business_size: BusinessSize
    prefers_low_admin_overhead: bool = False


class BuyerPreferences(BaseModel):
    priority: list[str] = Field(default_factory=lambda: ["cost", "relevance", "risk_reduction"])


class AdjacentNeedsPolicy(BaseModel):
    allow_relevant_bundles: bool = True
    max_irrelevant_extras: int = 1


class IntentHello(BaseModel):
    negotiation_id: str
    intent: str
    constraints: IntentConstraints
    preferences: BuyerPreferences = Field(default_factory=BuyerPreferences)
    adjacent_needs_policy: AdjacentNeedsPolicy = Field(default_factory=AdjacentNeedsPolicy)


# ---------------------------------------------------------------------------
# Offer / Seller side
# ---------------------------------------------------------------------------

class BaseMatch(BaseModel):
    service: str
    monthly_price: float
    fit_score: float  # 0.0 – 1.0


class BundleExtension(BaseModel):
    service: str
    price_delta: float = 0.0          # additional monthly cost (0 = free during promo)
    duration_months: int = 36
    estimated_market_value: float     # $
    relevance_score: float            # 0.0 – 1.0
    risk_reduction_score: float       # 0.0 – 1.0
    time_savings_score: float         # 0.0 – 1.0
    lock_in_risk: LockInRisk = LockInRisk.low
    future_cost_uncertainty: float    # 0.0 – 1.0  (higher = more uncertain)


class BundleRationale(BaseModel):
    predicted_admin_time_saved_hours_per_year: float
    predicted_external_service_cost_avoided: float
    lock_in_risk_summary: str


class Disclosures(BaseModel):
    future_pricing_disclosed: bool = False
    service_limits_disclosed: bool = False
    renewal_terms_disclosed: bool = False
    cancellation_terms_disclosed: bool = False


class OfferHello(BaseModel):
    negotiation_id: str
    offer_id: str
    provider_id: str
    base_match: BaseMatch
    bundle_extensions: list[BundleExtension] = Field(default_factory=list)
    bundle_rationale: BundleRationale
    disclosures: Disclosures


# ---------------------------------------------------------------------------
# Evaluation
# ---------------------------------------------------------------------------

class ExtensionScore(BaseModel):
    service: str
    primary_fit: float = 0.0
    adjacent_benefit: float = 0.0
    risk_reduction: float = 0.0
    time_savings: float = 0.0
    lock_in_penalty: float = 0.0
    future_cost_penalty: float = 0.0
    irrelevance_penalty: float = 0.0
    overall_score: float = 0.0
    status: EvaluationStatus
    reasoning_summary: str


class ScoreBreakdown(BaseModel):
    base_service: ExtensionScore
    extensions: list[ExtensionScore] = Field(default_factory=list)


class EvaluationResult(BaseModel):
    negotiation_id: str
    offer_id: str
    score_breakdown: ScoreBreakdown
    clarification_needed: bool
    clarification_questions: list[str] = Field(default_factory=list)
    preliminary_accepted: list[str] = Field(default_factory=list)
    preliminary_rejected: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Clarification
# ---------------------------------------------------------------------------

class ClarificationRequest(BaseModel):
    negotiation_id: str
    offer_id: str
    questions: list[str]


class ClarificationResponse(BaseModel):
    negotiation_id: str
    offer_id: str
    answers: dict[str, Any]


# ---------------------------------------------------------------------------
# Final selection
# ---------------------------------------------------------------------------

class FinalSelection(BaseModel):
    negotiation_id: str
    selected_provider: str
    accepted_services: list[str]
    rejected_services: list[str]
    final_rationale: str


# ---------------------------------------------------------------------------
# Server-side state
# ---------------------------------------------------------------------------

class NegotiationState(BaseModel):
    negotiation_id: str
    intent: IntentHello | None = None
    offer: OfferHello | None = None
    evaluation: EvaluationResult | None = None
    clarification_request: ClarificationRequest | None = None
    clarification_response: ClarificationResponse | None = None
    final_selection: FinalSelection | None = None
