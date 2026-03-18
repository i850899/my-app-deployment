# Agent-to-Agent Negotiation Protocol — Technical Reference

This document covers three things:

1. **The protocol** — the message types and rules that govern a negotiation session.
2. **The transaction walkthrough** — every step of the demo scenario with the exact
   JSON exchanged and the resulting server state after each step.
3. **The implementation files** — what each source file does and how they connect.
4. **Manual Swagger UI walkthrough** — how to drive the same negotiation by hand
   using the browser-based API explorer.

---

## Table of Contents

- [1. Protocol Overview](#1-protocol-overview)
- [2. Message Types](#2-message-types)
- [3. Transaction Walkthrough](#3-transaction-walkthrough)
  - [Step 1 — IntentHello](#step-1--intenthello)
  - [Step 2 — OfferHello](#step-2--offerhello)
  - [Step 3 — EvaluateOffer](#step-3--evaluateoffer)
  - [Step 4 — ClarificationRequest](#step-4--clarificationrequest)
  - [Step 5 — ClarificationResponse](#step-5--clarificationresponse)
  - [Step 6 — FinalSelection](#step-6--finalselection)
- [4. Implementation Files](#4-implementation-files)
- [5. Manual Swagger UI Walkthrough](#5-manual-swagger-ui-walkthrough)

---

## 1. Protocol Overview

Traditional advertising sends natural-language copy to human readers.
This protocol replaces that with **typed, machine-readable messages** exchanged
between a buyer agent and a seller agent over HTTP.

```
Buyer Agent  ──────────────────────────────────────  Server (Seller Agent)
     │                                                        │
     │  POST /intent-hello  {IntentHello}                     │
     │ ──────────────────────────────────────────────────────>│
     │ <─────────────────────────────────────────────────────-│
     │              {status: "acknowledged"}                   │
     │                                                        │
     │  POST /offer-hello  {negotiation_id}                   │
     │ ──────────────────────────────────────────────────────>│
     │ <─────────────────────────────────────────────────────-│
     │                    {OfferHello}                         │
     │                                                        │
     │  POST /evaluate-offer  {EvaluateRequest}               │
     │ ──────────────────────────────────────────────────────>│
     │ <─────────────────────────────────────────────────────-│
     │                  {EvaluationResult}                     │
     │                                                        │
     │  POST /clarify  {ClarificationRequest}                 │
     │ ──────────────────────────────────────────────────────>│
     │ <─────────────────────────────────────────────────────-│
     │                {ClarificationResponse}                  │
     │                                                        │
     │  POST /finalize  {FinalizeRequest}                     │
     │ ──────────────────────────────────────────────────────>│
     │ <─────────────────────────────────────────────────────-│
     │                  {FinalSelection}                       │
```

Key design decisions:

- **Stateful on the server.** The server stores the full `NegotiationState` keyed by
  `negotiation_id`.  The client is stateless between calls.
- **Disclosure gating.** The buyer will not finalize a bundle extension whose
  post-promotional pricing or service limits are undisclosed.  Incomplete disclosures
  trigger a `ClarificationRequest` before a final decision is made.
- **Deterministic scoring.** The buyer scores every extension with a transparent
  additive/subtractive formula.  No LLM inference, no randomness.
- **Explicit rejection.** Services that score below threshold are explicitly listed in
  `rejected_services`, not silently dropped.

---

## 2. Message Types

| Type | Direction | Purpose |
|---|---|---|
| `IntentHello` | Buyer → Server | Buyer declares intent, constraints, preferences |
| `OfferHello` | Server → Buyer | Seller returns a typed offer with disclosures flag |
| `EvaluationResult` | Server → Buyer | Scored breakdown; may include clarification request |
| `ClarificationRequest` | Buyer → Server | Questions about undisclosed pricing / limits |
| `ClarificationResponse` | Server → Buyer | Full disclosure answers |
| `FinalSelection` | Server → Buyer | Accepted and rejected services with rationale |

Supporting sub-types: `IntentConstraints`, `BuyerPreferences`, `AdjacentNeedsPolicy`,
`BaseMatch`, `BundleExtension`, `BundleRationale`, `Disclosures`,
`ExtensionScore`, `ScoreBreakdown`, `NegotiationState`.

Enums: `BusinessSize` (small / medium / large), `LockInRisk` (low / medium / high),
`EvaluationStatus` (accepted / rejected / clarification_needed).

---

## 3. Transaction Walkthrough

All examples use `negotiation_id = "demo-001"`.
"Server state" shows the in-memory `NegotiationState` object after each step.

---

### Step 1 — IntentHello

**Endpoint:** `POST /intent-hello`

The buyer agent constructs an `IntentHello` that describes exactly what it wants and
what constraints it will not compromise on.

#### Request body

```json
{
  "negotiation_id": "demo-001",
  "intent": "subscribe_payroll_accounting",
  "constraints": {
    "max_monthly_price": 150.0,
    "business_size": "small",
    "prefers_low_admin_overhead": true
  },
  "preferences": {
    "priority": ["cost", "relevance", "risk_reduction"]
  },
  "adjacent_needs_policy": {
    "allow_relevant_bundles": true,
    "max_irrelevant_extras": 1
  }
}
```

**What the server does:**
Creates a new `NegotiationState` object with `intent` populated and all other fields
set to `null`.  Stores it at `_store["demo-001"]`.

#### Response

```json
{
  "status": "acknowledged",
  "negotiation_id": "demo-001",
  "message": "Intent received for 'subscribe_payroll_accounting'"
}
```

#### Server state after Step 1

```
NegotiationState {
  negotiation_id:         "demo-001"
  intent:                 <IntentHello as above>
  offer:                  null
  evaluation:             null
  clarification_request:  null
  clarification_response: null
  final_selection:        null
}
```

---

### Step 2 — OfferHello

**Endpoint:** `POST /offer-hello`

The buyer requests the seller's offer.  In a real system this would trigger a
catalog lookup; here the server calls `make_offer()` from `sample_data.py`.

#### Request body

```json
{ "negotiation_id": "demo-001" }
```

**What the server does:**
Calls `sample_data.make_offer("demo-001")` and stores the result in
`state.offer`.

**Important:** The `disclosures` block is intentionally set to all-`false`:

```json
"disclosures": {
  "future_pricing_disclosed": false,
  "service_limits_disclosed": false,
  "renewal_terms_disclosed": false,
  "cancellation_terms_disclosed": false
}
```

This is the "dark pattern trigger": the seller offers free extras without revealing
what they cost after the promotional term ends.  The buyer agent detects this and will
refuse to finalize the extras until disclosures are provided.

#### Response (OfferHello)

```json
{
  "negotiation_id": "demo-001",
  "offer_id": "offer-27",
  "provider_id": "payroll.vendorA",
  "base_match": {
    "service": "payroll_accounting",
    "monthly_price": 130.0,
    "fit_score": 0.93
  },
  "bundle_extensions": [
    {
      "service": "tax_filing",
      "price_delta": 0.0,
      "duration_months": 36,
      "estimated_market_value": 900.0,
      "relevance_score": 0.91,
      "risk_reduction_score": 0.85,
      "time_savings_score": 0.80,
      "lock_in_risk": "low",
      "future_cost_uncertainty": 0.60
    },
    {
      "service": "audit_preparation",
      "price_delta": 0.0,
      "duration_months": 36,
      "estimated_market_value": 1500.0,
      "relevance_score": 0.76,
      "risk_reduction_score": 0.88,
      "time_savings_score": 0.55,
      "lock_in_risk": "low",
      "future_cost_uncertainty": 0.65
    },
    {
      "service": "financial_planning",
      "price_delta": 0.0,
      "duration_months": 36,
      "estimated_market_value": 1200.0,
      "relevance_score": 0.52,
      "risk_reduction_score": 0.35,
      "time_savings_score": 0.30,
      "lock_in_risk": "medium",
      "future_cost_uncertainty": 0.70
    }
  ],
  "bundle_rationale": {
    "predicted_admin_time_saved_hours_per_year": 18.0,
    "predicted_external_service_cost_avoided": 2800.0,
    "lock_in_risk_summary": "low"
  },
  "disclosures": {
    "future_pricing_disclosed": false,
    "service_limits_disclosed": false,
    "renewal_terms_disclosed": false,
    "cancellation_terms_disclosed": false
  }
}
```

#### Server state after Step 2

```
NegotiationState {
  negotiation_id:         "demo-001"
  intent:                 <IntentHello — unchanged>
  offer:                  <OfferHello as above>
  evaluation:             null
  clarification_request:  null
  clarification_response: null
  final_selection:        null
}
```

---

### Step 3 — EvaluateOffer

**Endpoint:** `POST /evaluate-offer`

The buyer sends the offer back to the server, which runs the deterministic scoring
logic from `scoring.py` against the stored intent constraints.

#### Request body

```json
{
  "negotiation_id": "demo-001",
  "offer": { <OfferHello from Step 2> }
}
```

**What the server does:**

1. Retrieves the stored intent for `max_monthly_price`, `business_size`, and
   `prefers_low_admin_overhead`.
2. Checks whether all four disclosure flags are `true` → they are not, so
   `disclosures_complete = false`.
3. Scores the base service with `score_base_service()`.
4. Scores each extension with `score_extension()`.
5. Any extension scoring in `[0.55, 0.70)` with `disclosures_complete=false` gets
   `status = "clarification_needed"`.
6. Generates clarification questions if any extension is in that zone.
7. Stores the `EvaluationResult` in `state.evaluation`.

#### Scoring formula for extensions

```
overall = adjacent_benefit + risk_reduction + time_savings
        - lock_in_penalty - future_cost_penalty - irrelevance_penalty

where:
  adjacent_benefit   = relevance_score       × 0.50
  risk_reduction     = risk_reduction_score  × 0.30
  time_savings       = time_savings_score    × 0.20
  lock_in_penalty    = {low: 0.05, medium: 0.20, high: 0.40}
  future_cost_penalty = future_cost_uncertainty × 0.20
  irrelevance_penalty = 0.15  (if prefers_low_admin_overhead AND relevance < 0.60)

Thresholds:
  overall >= 0.70                        → accepted
  0.55 <= overall < 0.70, no disclosures → clarification_needed
  0.55 <= overall < 0.70, disclosures    → accepted
  overall < 0.55                         → rejected
```

#### Per-extension score breakdown

| Service | adj | risk | time | −lock | −fcost | −irrel | **overall** | status |
|---|---|---|---|---|---|---|---|---|
| tax_filing | 0.455 | 0.255 | 0.160 | 0.050 | 0.120 | 0.000 | **0.700** | accepted |
| audit_preparation | 0.380 | 0.264 | 0.110 | 0.050 | 0.130 | 0.000 | **0.574** | clarification_needed |
| financial_planning | 0.260 | 0.105 | 0.060 | 0.200 | 0.140 | 0.150 | **−0.065** | rejected |

Notes:
- `tax_filing` just reaches the 0.70 threshold → immediately accepted.
- `audit_preparation` scores 0.574: above the 0.55 floor but below 0.70, and
  disclosures are incomplete, so it is held in `clarification_needed`.
- `financial_planning` is negative.  The `medium` lock-in penalty (0.20) and the
  `irrelevance_penalty` (0.15, applied because `prefers_low_admin_overhead=true` and
  `relevance_score=0.52 < 0.60`) push it well below zero.

#### Response (EvaluationResult)

```json
{
  "negotiation_id": "demo-001",
  "offer_id": "offer-27",
  "score_breakdown": {
    "base_service": {
      "service": "payroll_accounting",
      "primary_fit": 0.93,
      "overall_score": 0.93,
      "status": "accepted",
      "reasoning_summary": "Fit score 0.93; price $130.0/mo vs max $150.0/mo → within budget"
    },
    "extensions": [
      {
        "service": "tax_filing",
        "adjacent_benefit": 0.455,
        "risk_reduction": 0.255,
        "time_savings": 0.160,
        "lock_in_penalty": 0.050,
        "future_cost_penalty": 0.120,
        "irrelevance_penalty": 0.000,
        "overall_score": 0.700,
        "status": "accepted",
        "reasoning_summary": "adj=0.455 | risk=0.255 | time=0.160 | -lock=0.050 | -fcost=0.120 | -irrel=0.000 | → 0.700 [accepted]"
      },
      {
        "service": "audit_preparation",
        "adjacent_benefit": 0.380,
        "risk_reduction": 0.264,
        "time_savings": 0.110,
        "lock_in_penalty": 0.050,
        "future_cost_penalty": 0.130,
        "irrelevance_penalty": 0.000,
        "overall_score": 0.574,
        "status": "clarification_needed",
        "reasoning_summary": "adj=0.380 | risk=0.264 | time=0.110 | -lock=0.050 | -fcost=0.130 | -irrel=0.000 | → 0.574 [clarification_needed]"
      },
      {
        "service": "financial_planning",
        "adjacent_benefit": 0.260,
        "risk_reduction": 0.105,
        "time_savings": 0.060,
        "lock_in_penalty": 0.200,
        "future_cost_penalty": 0.140,
        "irrelevance_penalty": 0.150,
        "overall_score": -0.065,
        "status": "rejected",
        "reasoning_summary": "adj=0.260 | risk=0.105 | time=0.060 | -lock=0.200 | -fcost=0.140 | -irrel=0.150 | → -0.065 [rejected]"
      }
    ]
  },
  "clarification_needed": true,
  "clarification_questions": [
    "What is the post-promotional monthly/annual price for each bundled service?",
    "What are the service limits and usage caps for audit_preparation?",
    "What are the renewal terms after the promotional period?",
    "What are the cancellation terms and any associated penalties?"
  ],
  "preliminary_accepted": ["payroll_accounting", "tax_filing"],
  "preliminary_rejected": ["financial_planning"]
}
```

#### Server state after Step 3

```
NegotiationState {
  negotiation_id:         "demo-001"
  intent:                 <IntentHello — unchanged>
  offer:                  <OfferHello — unchanged>
  evaluation:             <EvaluationResult as above>
  clarification_request:  null
  clarification_response: null
  final_selection:        null
}
```

---

### Step 4 — ClarificationRequest

**Endpoint:** `POST /clarify`

The buyer sends the list of questions generated in Step 3.  This step is driven by
the `clarification_needed: true` flag and the `clarification_questions` list in the
EvaluationResult.

#### Request body

```json
{
  "negotiation_id": "demo-001",
  "offer_id": "offer-27",
  "questions": [
    "What is the post-promotional monthly/annual price for each bundled service?",
    "What are the service limits and usage caps for audit_preparation?",
    "What are the renewal terms after the promotional period?",
    "What are the cancellation terms and any associated penalties?"
  ]
}
```

**What the server does:**
Stores the request in `state.clarification_request`.  (The full response is
assembled in the same handler — see Step 5.)

---

### Step 5 — ClarificationResponse

The `/clarify` endpoint both receives the questions and returns the seller's answers
in a single round-trip.

**What the server does:**
Iterates over each question.  For each question it fuzzy-matches keywords against
the keys of `CLARIFICATION_ANSWERS` in `sample_data.py`, then always appends the
general `renewal_terms` and `cancellation_terms` answers.
Stores the response in `state.clarification_response`.

#### Response (ClarificationResponse)

```json
{
  "negotiation_id": "demo-001",
  "offer_id": "offer-27",
  "answers": {
    "post_offer_pricing_for_tax_filing": "$300/year after promotional term",
    "service_limits_for_tax_filing": "Covers up to 2 state returns and 1 federal return per year",
    "service_limits_for_audit_preparation": "Includes standard IRS/state response packet preparation up to 2 events/year",
    "post_offer_pricing_for_audit_preparation": "$400/year after promotional term",
    "post_offer_pricing_for_financial_planning": "$40/month after promotional window",
    "service_limits_for_financial_planning": "Quarterly review sessions; no asset management",
    "renewal_terms": "Annual renewal after promotional term; 30-day notice to cancel",
    "cancellation_terms": "No cancellation penalty during or after promotional term"
  }
}
```

#### Server state after Step 5

```
NegotiationState {
  negotiation_id:         "demo-001"
  intent:                 <IntentHello — unchanged>
  offer:                  <OfferHello — unchanged>
  evaluation:             <EvaluationResult — unchanged>
  clarification_request:  <ClarificationRequest from Step 4>
  clarification_response: <ClarificationResponse as above>
  final_selection:        null
}
```

---

### Step 6 — FinalSelection

**Endpoint:** `POST /finalize`

The buyer submits the evaluation result and clarification response.  The server
re-scores every extension that was previously `clarification_needed`, this time with
`disclosures_complete=True`.

#### Request body

```json
{
  "negotiation_id": "demo-001",
  "evaluation": { <EvaluationResult from Step 3> },
  "clarification_response": { <ClarificationResponse from Step 5> }
}
```

**What the server does:**

1. Reads the stored `intent` and `offer` from state (these are authoritative — the
   server does not trust the re-submitted copies for re-scoring, it looks up the
   original `BundleExtension` objects).
2. Base service: `payroll_accounting` was `accepted` → goes to `accepted_services`.
3. `tax_filing` was `accepted` in Step 3 → carried forward to `accepted_services`.
4. `audit_preparation` was `clarification_needed` → re-scored with
   `disclosures_complete=True`.  Score is 0.574 ≥ 0.55 → `accepted`.
5. `financial_planning` was `rejected` in Step 3 → carried forward to
   `rejected_services`.
6. `FinalSelection` is stored in `state.final_selection`.

#### Response (FinalSelection)

```json
{
  "negotiation_id": "demo-001",
  "selected_provider": "payroll.vendorA",
  "accepted_services": [
    "payroll_accounting",
    "tax_filing",
    "audit_preparation"
  ],
  "rejected_services": [
    "financial_planning"
  ],
  "final_rationale": "Accepted the base payroll service and the most relevant adjacent services after clarification. Rejected financial planning because its relevance and risk-reduction benefit were lower for this buyer profile."
}
```

#### Server state after Step 6 (terminal state)

```
NegotiationState {
  negotiation_id:         "demo-001"
  intent:                 <IntentHello — unchanged>
  offer:                  <OfferHello — unchanged>
  evaluation:             <EvaluationResult — unchanged>
  clarification_request:  <ClarificationRequest — unchanged>
  clarification_response: <ClarificationResponse — unchanged>
  final_selection:        <FinalSelection as above>
}
```

The negotiation is complete.  Inspect the full terminal state at any time with:

```
GET /demo-state/demo-001
```

---

## 4. Implementation Files

### `models.py` — shared data types

Every message type and enum used across the project is defined here as a Pydantic
`BaseModel`.  Nothing in this file contains business logic.  Importing from here is
the only way to reference message shapes, which prevents schema drift between the
server and client.

Key design points:
- `NegotiationState` holds all six possible message slots as `Optional` fields
  (all default to `None`).  The server populates them one by one as the negotiation
  progresses.
- `EvaluationStatus` is a `str` enum so it serialises cleanly to JSON without extra
  conversion.
- `LockInRisk` is a `str` enum used in both the offer (`BundleExtension`) and the
  scoring penalty table.

```
models.py
  ├── Enums: BusinessSize, LockInRisk, EvaluationStatus
  ├── Buyer intent: IntentConstraints, BuyerPreferences,
  │                AdjacentNeedsPolicy, IntentHello
  ├── Seller offer: BaseMatch, BundleExtension, BundleRationale,
  │                 Disclosures, OfferHello
  ├── Evaluation:   ExtensionScore, ScoreBreakdown, EvaluationResult
  ├── Clarification: ClarificationRequest, ClarificationResponse
  ├── Outcome:      FinalSelection
  └── State:        NegotiationState
```

---

### `sample_data.py` — seller scenario

Provides two things:

1. **`make_offer(negotiation_id)`** — returns a fully-constructed `OfferHello` with
   hard-coded scores for `payroll.vendorA`.  Disclosures are all `False` by design.
2. **`CLARIFICATION_ANSWERS`** — a dict of answer strings keyed by canonical
   disclosure topic names.  The `/clarify` endpoint uses fuzzy keyword matching
   against these keys.

The intentional incompleteness of the first offer is the structural feature that
forces the negotiation to include a clarification round.

---

### `scoring.py` — buyer scoring engine

All decision logic lives here.  No I/O, no side effects, pure functions.

| Function | Purpose |
|---|---|
| `score_base_service(fit_score, monthly_price, max_monthly_price)` | Scores the primary service; applies a hard 0.50 penalty if price exceeds the buyer's ceiling |
| `score_extension(ext, constraints, disclosures_complete)` | Scores one `BundleExtension`; applies irrelevance penalty for low-relevance services when buyer prefers low admin overhead |
| `build_clarification_questions(extension_scores, disclosures_complete)` | Returns the canned question list when any extension is in `clarification_needed` state |

The formula is additive so every component is visible in the `reasoning_summary`
field of each `ExtensionScore`.  Thresholds:

```python
ACCEPT_THRESHOLD                    = 0.70
ACCEPT_WITH_CLARIFICATION_THRESHOLD = 0.55
```

Lock-in penalty weights:

```python
LOCK_IN_PENALTY_MAP = {low: 0.05, medium: 0.20, high: 0.40}
```

---

### `server.py` — FastAPI application

Owns all HTTP endpoints and the in-memory `_store` dict.  Business logic is
deliberately kept thin here; the server calls `scoring.py` and `sample_data.py`
rather than embedding calculations inline.

| Endpoint | Handler | What it mutates in `_store` |
|---|---|---|
| `GET /health` | `health()` | nothing |
| `GET /schema` | `schema()` | nothing |
| `POST /intent-hello` | `intent_hello()` | creates `NegotiationState`; sets `.intent` |
| `POST /offer-hello` | `offer_hello()` | sets `.offer` |
| `POST /evaluate-offer` | `evaluate_offer()` | sets `.evaluation` |
| `POST /clarify` | `clarify()` | sets `.clarification_request` and `.clarification_response` |
| `POST /finalize` | `finalize()` | sets `.final_selection` |
| `GET /demo-state/{id}` | `demo_state()` | nothing (read-only) |

Three small internal Pydantic models (`OfferRequest`, `EvaluateRequest`,
`FinalizeRequest`) handle endpoint bodies that don't map directly to the protocol
models.

---

### `client.py` — buyer agent HTTP client

Five functions, one per protocol step that the buyer initiates.  Uses `httpx` for
synchronous HTTP.  Each function:

- Accepts typed model objects as input.
- Posts to the corresponding server endpoint.
- Returns a typed model object parsed from the JSON response.

The client holds no state between calls — the `negotiation_id` string is threaded
through manually.

---

### `transcript_utils.py` — console output and persistence

Three responsibilities:

1. **`step_header(step, description)`** — prints a `rich` rule with the step counter.
2. **`pretty_json(data, title)`** — renders a dict as syntax-highlighted JSON inside a
   `rich` Panel.
3. **`score_table(extensions)`** — renders a `rich` Table with one row per extension,
   all score components visible, status colour-coded (green / yellow / red).
4. **`save_transcript(negotiation_id, steps, directory)`** — writes the full step list
   to `transcripts/{negotiation_id}-transcript.json`.

---

### `demo_run.py` — end-to-end orchestrator

Ties everything together:

1. Starts `uvicorn` in a subprocess (`--log-level error` to suppress noise).
2. Polls `GET /health` until the server responds.
3. Calls the five client functions in order, printing step headers and payloads.
4. Calls `save_transcript()` at the end.
5. Terminates the server process in a `finally` block.

This file is the only place that knows the `NEGOTIATION_ID` constant and the server
`BASE_URL`.

---

### `tests/test_scoring.py` — unit tests for scoring logic

Five tests, all using hard-coded buyer constraints and the default `sample_data`
offer:

| Test | Assertion |
|---|---|
| `test_base_payroll_accepted` | base service scores ≥ 0.70 and status is `accepted` |
| `test_tax_filing_scores_above_financial_planning` | tax overall > financial_planning overall |
| `test_audit_prep_accepted_after_clarification` | audit score ≥ 0.55; status `accepted` when `disclosures_complete=True` |
| `test_financial_planning_rejected` | financial_planning status is `rejected` |
| `test_clarification_needed_when_disclosures_incomplete` | audit_preparation status is `clarification_needed` when `disclosures_complete=False` |

---

### `tests/test_api_shapes.py` — integration tests via TestClient

Seven tests using FastAPI's `TestClient` (no real HTTP, in-process):

| Test | What it checks |
|---|---|
| `test_health` | 200, `status == "ok"` |
| `test_schema` | 200, `protocol` and `message_types` keys present |
| `test_intent_hello` | 200, `negotiation_id` echoed, `status == "acknowledged"` |
| `test_offer_hello` | 200, `offer_id`, `base_match`, `bundle_extensions` present; 3 extensions |
| `test_evaluate_offer` | 200, `score_breakdown` and `clarification_needed` present |
| `test_clarify` | 200, `answers` is a non-empty dict |
| `test_finalize` | 200, `payroll_accounting` in accepted, `financial_planning` in rejected |

---

## 5. Manual Swagger UI Walkthrough

FastAPI automatically generates an OpenAPI spec and serves a Swagger UI at
`http://127.0.0.1:8000/docs`.

### Starting the server

```bash
uvicorn server:app --reload
```

Open `http://127.0.0.1:8000/docs` in your browser.

You will see all eight endpoints listed.  Use the steps below to walk through the
same negotiation that `demo_run.py` performs automatically.

---

### Step 1 — POST /intent-hello

1. Click **POST /intent-hello** → **Try it out**.
2. Paste this body and click **Execute**:

```json
{
  "negotiation_id": "swagger-001",
  "intent": "subscribe_payroll_accounting",
  "constraints": {
    "max_monthly_price": 150.0,
    "business_size": "small",
    "prefers_low_admin_overhead": true
  },
  "preferences": {
    "priority": ["cost", "relevance", "risk_reduction"]
  },
  "adjacent_needs_policy": {
    "allow_relevant_bundles": true,
    "max_irrelevant_extras": 1
  }
}
```

**Expected response — 200:**

```json
{
  "status": "acknowledged",
  "negotiation_id": "swagger-001",
  "message": "Intent received for 'subscribe_payroll_accounting'"
}
```

---

### Step 2 — POST /offer-hello

1. Click **POST /offer-hello** → **Try it out**.
2. Paste this body and click **Execute**:

```json
{ "negotiation_id": "swagger-001" }
```

**Expected response — 200:**
You will receive the full `OfferHello` JSON (same structure as shown in Step 2 above,
with `negotiation_id: "swagger-001"` and all four disclosure flags set to `false`).

**Copy the entire response body** — you will need to paste it into Step 3.

---

### Step 3 — POST /evaluate-offer

1. Click **POST /evaluate-offer** → **Try it out**.
2. Paste this body (substitute the offer object you copied from Step 2):

```json
{
  "negotiation_id": "swagger-001",
  "offer": { <paste the OfferHello response from Step 2 here> }
}
```

**Expected response — 200:**
You will receive the `EvaluationResult`.  Check that:
- `score_breakdown.base_service.status` is `"accepted"`
- `score_breakdown.extensions[0].service` is `"tax_filing"` with `status: "accepted"`
- `score_breakdown.extensions[1].service` is `"audit_preparation"` with `status: "clarification_needed"`
- `score_breakdown.extensions[2].service` is `"financial_planning"` with `status: "rejected"`
- `clarification_needed` is `true`
- `clarification_questions` contains 4 strings

**Copy the entire response body** — you will need it for Step 6.

---

### Step 4 & 5 — POST /clarify (combined)

1. Click **POST /clarify** → **Try it out**.
2. Paste this body (use `"offer_id": "offer-27"` which appeared in the OfferHello):

```json
{
  "negotiation_id": "swagger-001",
  "offer_id": "offer-27",
  "questions": [
    "What is the post-promotional monthly/annual price for each bundled service?",
    "What are the service limits and usage caps for audit_preparation?",
    "What are the renewal terms after the promotional period?",
    "What are the cancellation terms and any associated penalties?"
  ]
}
```

**Expected response — 200:**
You will receive the `ClarificationResponse` with an `answers` dict containing 8
entries (post-promotional pricing for all three services, service limits, renewal and
cancellation terms).

**Copy the entire response body** — you will need it for Step 6.

---

### Step 6 — POST /finalize

1. Click **POST /finalize** → **Try it out**.
2. Paste this body (substitute the copied payloads from Steps 3 and 5):

```json
{
  "negotiation_id": "swagger-001",
  "evaluation": { <paste the EvaluationResult from Step 3> },
  "clarification_response": { <paste the ClarificationResponse from Step 5> }
}
```

**Expected response — 200:**

```json
{
  "negotiation_id": "swagger-001",
  "selected_provider": "payroll.vendorA",
  "accepted_services": [
    "payroll_accounting",
    "tax_filing",
    "audit_preparation"
  ],
  "rejected_services": [
    "financial_planning"
  ],
  "final_rationale": "Accepted the base payroll service and the most relevant adjacent services after clarification. Rejected financial planning because its relevance and risk-reduction benefit were lower for this buyer profile."
}
```

---

### Inspecting state at any point

Use **GET /demo-state/{negotiation_id}** to inspect the full server-side
`NegotiationState` after any step.

1. Click **GET /demo-state/{negotiation_id}** → **Try it out**.
2. Enter `swagger-001` in the `negotiation_id` path parameter.
3. Click **Execute**.

After completing all six steps the response will contain all six message slots
populated: `intent`, `offer`, `evaluation`, `clarification_request`,
`clarification_response`, and `final_selection`.

> **Tip:** Run this after each step to watch the state grow.  After Step 1 only
> `intent` is non-null.  After Step 6 all fields are populated.

---

### Alternative: Redoc

FastAPI also serves a Redoc view at `http://127.0.0.1:8000/redoc`.
Redoc renders the schema more cleanly but does not support Try-it-out execution.
It is useful for reading model field descriptions and reviewing the full OpenAPI spec.

---

### Notes on the Swagger UI workflow

- **Use a consistent `negotiation_id`** across all steps.  If you mix IDs you will
  get 404 errors from `/offer-hello`, `/evaluate-offer`, `/clarify`, and `/finalize`.
- **Server state is in-memory.**  Restarting `uvicorn` clears all negotiations.
- **`/finalize` requires prior `/intent-hello` and `/offer-hello`** to have been
  called for the same `negotiation_id`, because the handler re-reads the stored
  `intent` and `offer` to re-score `clarification_needed` extensions.
- You can run multiple independent negotiations in parallel simply by using different
  `negotiation_id` strings.
