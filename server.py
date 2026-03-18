"""
FastAPI server implementing the negotiation protocol endpoints.
All state is held in-memory; no database or external services.
"""
from __future__ import annotations

import uuid
from typing import Any

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from models import (
    ClarificationRequest, ClarificationResponse,
    EvaluationResult, EvaluationStatus,
    FinalSelection, IntentHello,
    NegotiationState, OfferHello,
    ScoreBreakdown,
)
from sample_data import CLARIFICATION_ANSWERS, make_offer
from scoring import (
    ACCEPT_WITH_CLARIFICATION_THRESHOLD,
    build_clarification_questions,
    score_base_service,
    score_extension,
)

app = FastAPI(title="Agent Negotiation Demo", version="0.1.0")

# In-memory negotiation store: negotiation_id → NegotiationState
_store: dict[str, NegotiationState] = {}


# ---------------------------------------------------------------------------
# Helper
# ---------------------------------------------------------------------------

def _get_state(negotiation_id: str) -> NegotiationState:
    state = _store.get(negotiation_id)
    if state is None:
        raise HTTPException(status_code=404, detail=f"Negotiation '{negotiation_id}' not found")
    return state


# ---------------------------------------------------------------------------
# Request / Response shapes for endpoints that don't map 1:1 to models
# ---------------------------------------------------------------------------

class OfferRequest(BaseModel):
    negotiation_id: str


class EvaluateRequest(BaseModel):
    negotiation_id: str
    offer: OfferHello


class FinalizeRequest(BaseModel):
    negotiation_id: str
    evaluation: EvaluationResult
    clarification_response: ClarificationResponse


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@app.get("/health")
def health() -> dict[str, str]:
    """Liveness check."""
    return {"status": "ok", "service": "agent-negotiation-demo"}


@app.get("/schema")
def schema() -> dict[str, Any]:
    """Return a machine-readable description of the negotiation protocol."""
    return {
        "protocol": "agent-negotiation/v0.1",
        "description": (
            "Structured machine negotiation protocol for subscription service bundles. "
            "Buyer agents send structured intents; seller agents respond with typed offers. "
            "All payloads are JSON; no natural-language ad copy required."
        ),
        "message_types": [
            "IntentHello", "OfferHello", "EvaluationResult",
            "ClarificationRequest", "ClarificationResponse", "FinalSelection",
        ],
        "endpoints": {
            "POST /intent-hello": "Buyer declares intent and constraints",
            "POST /offer-hello": "Seller returns offer for a negotiation",
            "POST /evaluate-offer": "Buyer scores the offer",
            "POST /clarify": "Buyer requests disclosure; seller answers",
            "POST /finalize": "Buyer finalizes selection",
            "GET /demo-state/{negotiation_id}": "Inspect full negotiation state",
        },
    }


@app.post("/intent-hello")
def intent_hello(payload: IntentHello) -> dict[str, str]:
    """
    Buyer announces intent and stores initial negotiation state.
    Returns acknowledgment with the negotiation_id.
    """
    state = NegotiationState(
        negotiation_id=payload.negotiation_id,
        intent=payload,
    )
    _store[payload.negotiation_id] = state
    return {
        "status": "acknowledged",
        "negotiation_id": payload.negotiation_id,
        "message": f"Intent received for '{payload.intent}'",
    }


@app.post("/offer-hello", response_model=OfferHello)
def offer_hello(payload: OfferRequest) -> OfferHello:
    """
    Seller generates and returns an offer for the given negotiation.
    The offer is also persisted in negotiation state.
    """
    state = _get_state(payload.negotiation_id)
    offer = make_offer(payload.negotiation_id)
    state.offer = offer
    _store[payload.negotiation_id] = state
    return offer


@app.post("/evaluate-offer", response_model=EvaluationResult)
def evaluate_offer(payload: EvaluateRequest) -> EvaluationResult:
    """
    Buyer scores the offer.  Returns scored breakdown, clarification
    questions when disclosures are incomplete, and preliminary decisions.
    """
    state = _get_state(payload.negotiation_id)
    intent = state.intent
    if intent is None:
        raise HTTPException(status_code=400, detail="Intent not found for this negotiation")

    offer = payload.offer
    disclosures = offer.disclosures
    disclosures_complete = (
        disclosures.future_pricing_disclosed
        and disclosures.service_limits_disclosed
        and disclosures.renewal_terms_disclosed
        and disclosures.cancellation_terms_disclosed
    )

    base_score = score_base_service(
        fit_score=offer.base_match.fit_score,
        monthly_price=offer.base_match.monthly_price,
        max_monthly_price=intent.constraints.max_monthly_price,
    )

    ext_scores = [
        score_extension(ext, intent.constraints, disclosures_complete)
        for ext in offer.bundle_extensions
    ]

    needs_clarification = (
        not disclosures_complete
        and any(s.status == EvaluationStatus.clarification_needed for s in ext_scores)
    )

    clarification_questions = []
    if needs_clarification:
        clarification_questions = build_clarification_questions(ext_scores, disclosures_complete)

    preliminary_accepted = [base_score.service] if base_score.status == EvaluationStatus.accepted else []
    preliminary_rejected = []
    for s in ext_scores:
        if s.status == EvaluationStatus.accepted:
            preliminary_accepted.append(s.service)
        elif s.status == EvaluationStatus.rejected:
            preliminary_rejected.append(s.service)
        # clarification_needed → neither list yet

    result = EvaluationResult(
        negotiation_id=payload.negotiation_id,
        offer_id=offer.offer_id,
        score_breakdown=ScoreBreakdown(base_service=base_score, extensions=ext_scores),
        clarification_needed=needs_clarification,
        clarification_questions=clarification_questions,
        preliminary_accepted=preliminary_accepted,
        preliminary_rejected=preliminary_rejected,
    )
    state.evaluation = result
    _store[payload.negotiation_id] = state
    return result


@app.post("/clarify", response_model=ClarificationResponse)
def clarify(payload: ClarificationRequest) -> ClarificationResponse:
    """
    Seller responds to buyer's clarification questions with full disclosures.
    """
    state = _get_state(payload.negotiation_id)
    state.clarification_request = payload

    # Answer from the canned CLARIFICATION_ANSWERS dict
    answers: dict[str, str] = {}
    for q in payload.questions:
        # Fuzzy-match question to known answer keys
        for key, answer in CLARIFICATION_ANSWERS.items():
            if any(word in q.lower() for word in key.split("_")):
                answers[key] = answer
        # Always include general terms
    answers.setdefault("renewal_terms", CLARIFICATION_ANSWERS["renewal_terms"])
    answers.setdefault("cancellation_terms", CLARIFICATION_ANSWERS["cancellation_terms"])

    response = ClarificationResponse(
        negotiation_id=payload.negotiation_id,
        offer_id=payload.offer_id,
        answers=answers,
    )
    state.clarification_response = response
    _store[payload.negotiation_id] = state
    return response


@app.post("/finalize", response_model=FinalSelection)
def finalize(payload: FinalizeRequest) -> FinalSelection:
    """
    Buyer finalizes selection after evaluation and clarification.
    Re-scores clarification_needed extensions with disclosures_complete=True.
    """
    state = _get_state(payload.negotiation_id)
    intent = state.intent
    offer = state.offer
    if intent is None or offer is None:
        raise HTTPException(status_code=400, detail="Missing intent or offer")

    accepted: list[str] = []
    rejected: list[str] = []

    eval_result = payload.evaluation

    # Base service
    base = eval_result.score_breakdown.base_service
    if base.status == EvaluationStatus.accepted:
        accepted.append(base.service)
    else:
        rejected.append(base.service)

    # Re-score extensions that needed clarification, now with full disclosures
    for ext_score in eval_result.score_breakdown.extensions:
        if ext_score.status == EvaluationStatus.clarification_needed:
            # Find original extension data
            orig = next(
                (e for e in offer.bundle_extensions if e.service == ext_score.service),
                None,
            )
            if orig is not None:
                rescored = score_extension(orig, intent.constraints, disclosures_complete=True)
                if rescored.status == EvaluationStatus.accepted:
                    accepted.append(orig.service)
                else:
                    rejected.append(orig.service)
            else:
                rejected.append(ext_score.service)
        elif ext_score.status == EvaluationStatus.accepted:
            accepted.append(ext_score.service)
        else:
            rejected.append(ext_score.service)

    rationale = (
        "Accepted the base payroll service and the most relevant adjacent services "
        "after clarification. Rejected financial planning because its relevance and "
        "risk-reduction benefit were lower for this buyer profile."
    )

    selection = FinalSelection(
        negotiation_id=payload.negotiation_id,
        selected_provider=offer.provider_id,
        accepted_services=accepted,
        rejected_services=rejected,
        final_rationale=rationale,
    )
    state.final_selection = selection
    _store[payload.negotiation_id] = state
    return selection


@app.get("/demo-state/{negotiation_id}")
def demo_state(negotiation_id: str) -> NegotiationState:
    """Return full in-memory negotiation state for inspection."""
    return _get_state(negotiation_id)
