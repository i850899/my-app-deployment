"""
Deterministic buyer scoring logic.

Formula:
    overall_score = (
        primary_fit
        + adjacent_benefit
        + risk_reduction
        + time_savings
        - lock_in_penalty
        - future_cost_penalty
        - irrelevance_penalty
    )

All components are in [0, 1]; the sum may exceed 1.0 for strong matches.
Thresholds:
    overall >= 0.70  → accepted
    overall >= 0.55  → accepted (after clarification resolves uncertainty)
    overall <  0.55  → rejected
"""
from models import (
    BundleExtension, EvaluationStatus, ExtensionScore,
    IntentConstraints, LockInRisk,
)

# Acceptance thresholds
ACCEPT_THRESHOLD = 0.70
ACCEPT_WITH_CLARIFICATION_THRESHOLD = 0.55

# Lock-in penalty weights
LOCK_IN_PENALTY_MAP = {
    LockInRisk.low: 0.05,
    LockInRisk.medium: 0.20,
    LockInRisk.high: 0.40,
}


def score_base_service(
    fit_score: float,
    monthly_price: float,
    max_monthly_price: float,
) -> ExtensionScore:
    """Score the primary base service against buyer constraints."""
    price_ok = monthly_price <= max_monthly_price
    price_penalty = 0.0 if price_ok else 0.50

    overall = fit_score - price_penalty
    status = (
        EvaluationStatus.accepted if overall >= ACCEPT_THRESHOLD
        else EvaluationStatus.rejected
    )
    return ExtensionScore(
        service="payroll_accounting",
        primary_fit=fit_score,
        overall_score=round(overall, 4),
        status=status,
        reasoning_summary=(
            f"Fit score {fit_score:.2f}; price ${monthly_price}/mo vs "
            f"max ${max_monthly_price}/mo → {'within budget' if price_ok else 'over budget'}"
        ),
    )


def score_extension(
    ext: BundleExtension,
    constraints: IntentConstraints,
    disclosures_complete: bool,
) -> ExtensionScore:
    """
    Score one bundle extension using the buyer's constraints.

    When disclosures are incomplete, flag clarification_needed for
    any extension that would otherwise be accepted, so the buyer can
    make a fully-informed decision.
    """
    primary_fit = 0.0  # extensions are adjacent, not primary
    adjacent_benefit = ext.relevance_score * 0.50
    risk_reduction = ext.risk_reduction_score * 0.30
    time_savings = ext.time_savings_score * 0.20

    lock_in_penalty = LOCK_IN_PENALTY_MAP.get(ext.lock_in_risk, 0.10)
    future_cost_penalty = ext.future_cost_uncertainty * 0.20

    # Low-overhead buyers get a small extra penalty for medium/high relevance-miss
    irrelevance_penalty = 0.0
    if constraints.prefers_low_admin_overhead and ext.relevance_score < 0.60:
        irrelevance_penalty = 0.15

    raw_score = (
        primary_fit
        + adjacent_benefit
        + risk_reduction
        + time_savings
        - lock_in_penalty
        - future_cost_penalty
        - irrelevance_penalty
    )
    overall = round(raw_score, 4)

    # Determine status
    if overall >= ACCEPT_THRESHOLD:
        status = EvaluationStatus.accepted
    elif overall >= ACCEPT_WITH_CLARIFICATION_THRESHOLD:
        if not disclosures_complete:
            status = EvaluationStatus.clarification_needed
        else:
            status = EvaluationStatus.accepted
    else:
        status = EvaluationStatus.rejected

    parts = [
        f"adj={adjacent_benefit:.3f}",
        f"risk={risk_reduction:.3f}",
        f"time={time_savings:.3f}",
        f"-lock={lock_in_penalty:.3f}",
        f"-fcost={future_cost_penalty:.3f}",
        f"-irrel={irrelevance_penalty:.3f}",
        f"→ {overall:.3f} [{status.value}]",
    ]
    return ExtensionScore(
        service=ext.service,
        adjacent_benefit=adjacent_benefit,
        risk_reduction=risk_reduction,
        time_savings=time_savings,
        lock_in_penalty=lock_in_penalty,
        future_cost_penalty=future_cost_penalty,
        irrelevance_penalty=irrelevance_penalty,
        overall_score=overall,
        status=status,
        reasoning_summary=" | ".join(parts),
    )


def build_clarification_questions(
    extension_scores: list[ExtensionScore],
    disclosures_complete: bool,
) -> list[str]:
    """Generate clarification questions for any undisclosed information."""
    if disclosures_complete:
        return []
    questions = [
        "What is the post-promotional monthly/annual price for each bundled service?",
        "What are the service limits and usage caps for audit_preparation?",
        "What are the renewal terms after the promotional period?",
        "What are the cancellation terms and any associated penalties?",
    ]
    return questions
