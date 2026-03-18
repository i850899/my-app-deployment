"""
Hard-coded scenario data for the demo negotiation.
One seller profile (payroll.vendorA) with intentionally incomplete first-pass
disclosures, followed by a full clarification response.
"""
from models import (
    BaseMatch, BundleExtension, BundleRationale, Disclosures,
    LockInRisk, OfferHello,
)

PROVIDER_ID = "payroll.vendorA"
OFFER_ID = "offer-27"

# ---------------------------------------------------------------------------
# Seller offer (disclosures intentionally incomplete)
# ---------------------------------------------------------------------------

def make_offer(negotiation_id: str) -> OfferHello:
    """Return the canned seller offer for a given negotiation."""
    return OfferHello(
        negotiation_id=negotiation_id,
        offer_id=OFFER_ID,
        provider_id=PROVIDER_ID,
        base_match=BaseMatch(
            service="payroll_accounting",
            monthly_price=130.0,
            fit_score=0.93,
        ),
        bundle_extensions=[
            BundleExtension(
                service="tax_filing",
                price_delta=0.0,
                duration_months=36,
                estimated_market_value=900.0,
                relevance_score=0.91,
                risk_reduction_score=0.85,
                time_savings_score=0.80,
                lock_in_risk=LockInRisk.low,
                future_cost_uncertainty=0.60,
            ),
            BundleExtension(
                service="audit_preparation",
                price_delta=0.0,
                duration_months=36,
                estimated_market_value=1500.0,
                relevance_score=0.76,
                risk_reduction_score=0.88,
                time_savings_score=0.55,
                lock_in_risk=LockInRisk.low,
                future_cost_uncertainty=0.65,
            ),
            BundleExtension(
                service="financial_planning",
                price_delta=0.0,
                duration_months=36,
                estimated_market_value=1200.0,
                relevance_score=0.52,
                risk_reduction_score=0.35,
                time_savings_score=0.30,
                lock_in_risk=LockInRisk.medium,
                future_cost_uncertainty=0.70,
            ),
        ],
        bundle_rationale=BundleRationale(
            predicted_admin_time_saved_hours_per_year=18.0,
            predicted_external_service_cost_avoided=2800.0,
            lock_in_risk_summary="low",
        ),
        disclosures=Disclosures(
            future_pricing_disclosed=False,
            service_limits_disclosed=False,
            renewal_terms_disclosed=False,
            cancellation_terms_disclosed=False,
        ),
    )


# ---------------------------------------------------------------------------
# Clarification answers revealed by seller on request
# ---------------------------------------------------------------------------

CLARIFICATION_ANSWERS: dict[str, str] = {
    "post_offer_pricing_for_tax_filing": "$300/year after promotional term",
    "service_limits_for_tax_filing": "Covers up to 2 state returns and 1 federal return per year",
    "service_limits_for_audit_preparation": (
        "Includes standard IRS/state response packet preparation up to 2 events/year"
    ),
    "post_offer_pricing_for_audit_preparation": "$400/year after promotional term",
    "post_offer_pricing_for_financial_planning": "$40/month after promotional window",
    "service_limits_for_financial_planning": "Quarterly review sessions; no asset management",
    "renewal_terms": "Annual renewal after promotional term; 30-day notice to cancel",
    "cancellation_terms": "No cancellation penalty during or after promotional term",
}
