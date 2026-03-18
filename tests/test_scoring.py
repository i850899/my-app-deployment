"""
Unit tests for the deterministic scoring module.
Verifies that the buyer's scoring rules produce the expected outcomes
for the default demo scenario.
"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest

from models import BusinessSize, IntentConstraints, LockInRisk
from sample_data import make_offer
from scoring import (
    ACCEPT_WITH_CLARIFICATION_THRESHOLD,
    score_base_service,
    score_extension,
)

CONSTRAINTS = IntentConstraints(
    max_monthly_price=150.0,
    business_size=BusinessSize.small,
    prefers_low_admin_overhead=True,
)


@pytest.fixture
def offer():
    return make_offer("test-001")


@pytest.fixture
def extensions(offer):
    return {ext.service: ext for ext in offer.bundle_extensions}


def test_base_payroll_accepted(offer):
    """Base payroll service should score high and be accepted."""
    score = score_base_service(
        fit_score=offer.base_match.fit_score,
        monthly_price=offer.base_match.monthly_price,
        max_monthly_price=CONSTRAINTS.max_monthly_price,
    )
    assert score.overall_score >= 0.70
    assert score.status.value == "accepted"


def test_tax_filing_scores_above_financial_planning(extensions):
    """Tax filing should have a higher overall score than financial planning."""
    tax = score_extension(extensions["tax_filing"], CONSTRAINTS, disclosures_complete=True)
    fp = score_extension(extensions["financial_planning"], CONSTRAINTS, disclosures_complete=True)
    assert tax.overall_score > fp.overall_score, (
        f"Expected tax({tax.overall_score}) > fp({fp.overall_score})"
    )


def test_audit_prep_accepted_after_clarification(extensions):
    """Audit preparation should be accepted once disclosures are complete."""
    score = score_extension(
        extensions["audit_preparation"],
        CONSTRAINTS,
        disclosures_complete=True,
    )
    assert score.overall_score >= ACCEPT_WITH_CLARIFICATION_THRESHOLD
    assert score.status.value == "accepted"


def test_financial_planning_rejected(extensions):
    """Financial planning should be rejected for a small business buyer."""
    score = score_extension(
        extensions["financial_planning"],
        CONSTRAINTS,
        disclosures_complete=True,
    )
    assert score.status.value == "rejected", (
        f"Expected financial_planning to be rejected, got {score.status.value} "
        f"(score={score.overall_score})"
    )


def test_clarification_needed_when_disclosures_incomplete(extensions):
    """Extensions above the low threshold but below full threshold need clarification."""
    # audit_preparation sits in the clarification zone when disclosures are missing
    score = score_extension(
        extensions["audit_preparation"],
        CONSTRAINTS,
        disclosures_complete=False,
    )
    # Should be clarification_needed (not immediately accepted)
    assert score.status.value == "clarification_needed"
