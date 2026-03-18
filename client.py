"""
Buyer-agent HTTP client.  Each function corresponds to one step in the
negotiation protocol.  All calls are synchronous (httpx); no async needed
for a demo script.
"""
from __future__ import annotations

import httpx

from models import (
    ClarificationRequest, ClarificationResponse,
    EvaluationResult, FinalSelection, IntentHello,
    OfferHello,
)

DEFAULT_BASE_URL = "http://127.0.0.1:8000"


def _post(url: str, payload: dict) -> dict:
    resp = httpx.post(url, json=payload, timeout=10.0)
    resp.raise_for_status()
    return resp.json()


def send_intent_hello(intent: IntentHello, base_url: str = DEFAULT_BASE_URL) -> dict:
    """Step 1 – Buyer announces intent."""
    return _post(f"{base_url}/intent-hello", intent.model_dump())


def request_offer(negotiation_id: str, base_url: str = DEFAULT_BASE_URL) -> OfferHello:
    """Step 2 – Buyer requests seller offer."""
    data = _post(f"{base_url}/offer-hello", {"negotiation_id": negotiation_id})
    return OfferHello.model_validate(data)


def evaluate_offer(
    negotiation_id: str,
    offer: OfferHello,
    base_url: str = DEFAULT_BASE_URL,
) -> EvaluationResult:
    """Step 3 – Buyer scores the offer."""
    payload = {
        "negotiation_id": negotiation_id,
        "offer": offer.model_dump(),
    }
    data = _post(f"{base_url}/evaluate-offer", payload)
    return EvaluationResult.model_validate(data)


def request_clarification(
    negotiation_id: str,
    offer_id: str,
    questions: list[str],
    base_url: str = DEFAULT_BASE_URL,
) -> ClarificationResponse:
    """Step 4 – Buyer asks clarification questions."""
    req = ClarificationRequest(
        negotiation_id=negotiation_id,
        offer_id=offer_id,
        questions=questions,
    )
    data = _post(f"{base_url}/clarify", req.model_dump())
    return ClarificationResponse.model_validate(data)


def finalize(
    negotiation_id: str,
    evaluation: EvaluationResult,
    clarification_response: ClarificationResponse,
    base_url: str = DEFAULT_BASE_URL,
) -> FinalSelection:
    """Step 6 – Buyer finalizes selection."""
    payload = {
        "negotiation_id": negotiation_id,
        "evaluation": evaluation.model_dump(),
        "clarification_response": clarification_response.model_dump(),
    }
    data = _post(f"{base_url}/finalize", payload)
    return FinalSelection.model_validate(data)
