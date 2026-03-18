"""
Integration tests for API endpoint shapes using FastAPI TestClient.
"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest
from fastapi.testclient import TestClient

from server import app

client = TestClient(app)

INTENT_PAYLOAD = {
    "negotiation_id": "test-api-001",
    "intent": "subscribe_payroll_accounting",
    "constraints": {
        "max_monthly_price": 150.0,
        "business_size": "small",
        "prefers_low_admin_overhead": True,
    },
    "preferences": {"priority": ["cost", "relevance", "risk_reduction"]},
    "adjacent_needs_policy": {"allow_relevant_bundles": True, "max_irrelevant_extras": 1},
}


def test_health():
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


def test_schema():
    r = client.get("/schema")
    assert r.status_code == 200
    data = r.json()
    assert "protocol" in data
    assert "message_types" in data


def test_intent_hello():
    r = client.post("/intent-hello", json=INTENT_PAYLOAD)
    assert r.status_code == 200
    data = r.json()
    assert data["negotiation_id"] == "test-api-001"
    assert data["status"] == "acknowledged"


def test_offer_hello():
    # Ensure intent exists first
    client.post("/intent-hello", json=INTENT_PAYLOAD)
    r = client.post("/offer-hello", json={"negotiation_id": "test-api-001"})
    assert r.status_code == 200
    data = r.json()
    assert "offer_id" in data
    assert "base_match" in data
    assert "bundle_extensions" in data
    assert len(data["bundle_extensions"]) == 3


def test_evaluate_offer():
    client.post("/intent-hello", json=INTENT_PAYLOAD)
    offer_resp = client.post("/offer-hello", json={"negotiation_id": "test-api-001"})
    offer = offer_resp.json()

    r = client.post("/evaluate-offer", json={
        "negotiation_id": "test-api-001",
        "offer": offer,
    })
    assert r.status_code == 200
    data = r.json()
    assert "score_breakdown" in data
    assert "clarification_needed" in data
    assert isinstance(data["clarification_questions"], list)


def test_clarify():
    client.post("/intent-hello", json=INTENT_PAYLOAD)
    offer_resp = client.post("/offer-hello", json={"negotiation_id": "test-api-001"})
    offer = offer_resp.json()

    r = client.post("/clarify", json={
        "negotiation_id": "test-api-001",
        "offer_id": offer["offer_id"],
        "questions": [
            "What is the post-offer pricing for tax filing?",
            "What are the renewal terms?",
        ],
    })
    assert r.status_code == 200
    data = r.json()
    assert "answers" in data
    assert isinstance(data["answers"], dict)
    assert len(data["answers"]) > 0


def test_finalize():
    # Full flow
    nid = "test-finalize-001"
    intent_payload = {**INTENT_PAYLOAD, "negotiation_id": nid}
    client.post("/intent-hello", json=intent_payload)
    offer_resp = client.post("/offer-hello", json={"negotiation_id": nid})
    offer = offer_resp.json()

    eval_resp = client.post("/evaluate-offer", json={
        "negotiation_id": nid,
        "offer": offer,
    })
    evaluation = eval_resp.json()

    clarify_resp = client.post("/clarify", json={
        "negotiation_id": nid,
        "offer_id": offer["offer_id"],
        "questions": evaluation.get("clarification_questions", ["What are renewal terms?"]),
    })
    clarification = clarify_resp.json()

    r = client.post("/finalize", json={
        "negotiation_id": nid,
        "evaluation": evaluation,
        "clarification_response": clarification,
    })
    assert r.status_code == 200
    data = r.json()
    assert "accepted_services" in data
    assert "rejected_services" in data
    assert "payroll_accounting" in data["accepted_services"]
    assert "financial_planning" in data["rejected_services"]
