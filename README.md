# Agent-to-Agent Negotiation: Advantageous Up-Sell Proof of Concept

## Project Purpose

This project demonstrates how two software agents — a **buyer agent** and a **seller agent** — can negotiate a subscription bundle without human involvement, without natural-language persuasion, and without an LLM in the critical path.

The seller proposes a base service plus adjacent up-sell extensions. The buyer evaluates each extension using a deterministic scoring formula, requests mandatory disclosures when information is missing, and makes a final selection based on objective criteria.

The result is a pattern where up-sells are only accepted when they genuinely benefit the buyer — irrelevant or high-risk additions are automatically rejected.

---

## Conceptual Framing

Traditional up-sell is human-to-human (or ad copy). This proof-of-concept replaces that with a **structured machine protocol**:

- Buyer agents send typed `IntentHello` messages declaring constraints (budget, business size, risk preferences)
- Seller agents respond with typed `OfferHello` messages containing quantified service scores
- Evaluation is deterministic: the same inputs always produce the same decision
- Missing disclosures trigger a mandatory `ClarificationRequest` / `ClarificationResponse` round
- Every step is serialized to a JSON transcript — fully auditable

No LLM call, no natural language, no dark patterns.

---

## Architecture Overview

```
Buyer Agent                        Seller Agent (FastAPI server)
    │                                        │
    │──── POST /intent-hello ───────────────►│  Store intent
    │                                        │
    │──── POST /offer-hello ────────────────►│  Generate offer
    │◄─── OfferHello ───────────────────────│
    │                                        │
    │──── POST /evaluate-offer ─────────────►│  Score offer
    │◄─── EvaluationResult ─────────────────│
    │                                        │
    │──── POST /clarify ────────────────────►│  Request disclosures
    │◄─── ClarificationResponse ────────────│
    │                                        │
    │──── POST /finalize ───────────────────►│  Final selection
    │◄─── FinalSelection ────────────────────│
```

The scoring formula applied by the buyer:

```
overall_score = primary_fit
              + adjacent_benefit   (relevance_score × 0.50)
              + risk_reduction     (risk_reduction_score × 0.30)
              + time_savings       (time_savings_score × 0.20)
              - lock_in_penalty    (low=0.05, medium=0.20, high=0.40)
              - future_cost_penalty (future_cost_uncertainty × 0.20)
              - irrelevance_penalty (0.15 when low_admin_overhead preferred & relevance < 0.60)
```

Acceptance thresholds:
- `overall >= 0.70` → accepted immediately
- `0.55 <= overall < 0.70` → accepted after full disclosures
- `overall < 0.55` → rejected

---

## File Layout

```
my-app-deployment/
├── requirements.txt          # Python dependencies
├── models.py                 # Pydantic models for the negotiation protocol
├── sample_data.py            # Hard-coded demo scenario (payroll.vendorA)
├── scoring.py                # Deterministic buyer scoring logic
├── server.py                 # FastAPI server (seller agent + state store)
├── client.py                 # HTTP client functions (buyer agent)
├── transcript_utils.py       # Rich console output + transcript persistence
├── demo_run.py               # Full 6-step orchestrated demo
├── transcripts/              # Auto-created; JSON transcripts saved here
├── tests/
│   ├── __init__.py
│   ├── test_scoring.py       # Unit tests for scoring logic
│   └── test_api_shapes.py    # Integration tests using FastAPI TestClient
└── notebooks/
    ├── buyer_demo.ipynb      # Buyer perspective walkthrough
    └── seller_demo.ipynb     # Seller perspective walkthrough
```

---

## Install

```bash
cd /Users/I850899/my-app-deployment
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

---

## How to Run the Server

```bash
uvicorn server:app --reload --host 127.0.0.1 --port 8000
```

The server exposes:

| Method | Path | Description |
|--------|------|-------------|
| GET | `/health` | Liveness check |
| GET | `/schema` | Protocol schema |
| POST | `/intent-hello` | Buyer declares intent |
| POST | `/offer-hello` | Seller returns offer |
| POST | `/evaluate-offer` | Buyer scores offer |
| POST | `/clarify` | Buyer requests disclosure |
| POST | `/finalize` | Buyer finalizes selection |
| GET | `/demo-state/{id}` | Inspect full negotiation state |

Interactive API docs are available at `http://127.0.0.1:8000/docs`.

---

## How to Run the Client

With the server running in one terminal:

```bash
# In another terminal
python client.py  # (import and call individual functions)
```

Or use `httpx` directly:

```bash
python -c "
import httpx
r = httpx.get('http://127.0.0.1:8000/health')
print(r.json())
"
```

---

## How to Run the Full Demo

The demo starts its own server subprocess automatically:

```bash
python demo_run.py
```

This runs all 6 negotiation steps, prints a colour-coded transcript to the console using `rich`, and saves the full transcript to `transcripts/demo-001-transcript.json`.

---

## How to Run Tests

```bash
pytest tests/ -v
```

Expected output:

```
tests/test_scoring.py::test_base_payroll_accepted                    PASSED
tests/test_scoring.py::test_tax_filing_scores_above_financial_planning PASSED
tests/test_scoring.py::test_audit_prep_accepted_after_clarification  PASSED
tests/test_scoring.py::test_financial_planning_rejected              PASSED
tests/test_scoring.py::test_clarification_needed_when_disclosures_incomplete PASSED
tests/test_api_shapes.py::test_health                                PASSED
tests/test_api_shapes.py::test_schema                                PASSED
tests/test_api_shapes.py::test_intent_hello                          PASSED
tests/test_api_shapes.py::test_offer_hello                           PASSED
tests/test_api_shapes.py::test_evaluate_offer                        PASSED
tests/test_api_shapes.py::test_clarify                               PASSED
tests/test_api_shapes.py::test_finalize                              PASSED
```

---

## Sample Output Summary

Running `python demo_run.py` produces console output like:

```
──────────── Agent-to-Agent Negotiation Demo ────────────
  Starting FastAPI server…
  ✓ Server ready

──── [1/6] Buyer sends IntentHello ────
  ✓ Server acknowledged: Intent received for 'subscribe_payroll_accounting'

──── [2/6] Seller returns OfferHello ────
  ✓ Offer received: offer-27 from payroll.vendorA — base price $130.0/mo
  ⚠ Disclosures incomplete: future_pricing=False, service_limits=False, ...

──── [3/6] Buyer evaluates offer ────
  Base service: payroll_accounting  overall=0.930 → accepted

  Extension Score Breakdown
  Service               adj    risk   time  -lock  -fcost  -irrel  overall  status
  tax_filing          0.455   0.255  0.160  0.050   0.120   0.000    0.700  clarification_needed
  audit_preparation   0.380   0.264  0.110  0.050   0.130   0.000    0.574  clarification_needed
  financial_planning  0.260   0.105  0.060  0.200   0.140   0.150    -0.065 rejected

──── [4/6] Buyer requests clarification ────
  ? What is the post-promotional monthly/annual price for each bundled service?
  ...

──── [5/6] Seller responds to clarification ────
  ✓ 8 disclosure(s) provided

──── [6/6] Buyer finalizes selection ────
  Accepted services:
    ✓ payroll_accounting
    ✓ tax_filing
    ✓ audit_preparation
  Rejected services:
    ✗ financial_planning

  Transcript saved → transcripts/demo-001-transcript.json
```

---

## Limitations

- **In-memory state only**: The server loses all negotiation state on restart. No persistence layer.
- **Single seller**: The demo is hard-coded to one seller (`payroll.vendorA`). Multi-seller negotiation is not implemented.
- **Fuzzy clarification matching**: The server matches clarification questions to answers using simple substring search, not semantic matching.
- **No authentication**: The API has no auth. Suitable for local demo only.
- **Synchronous client**: The client uses blocking `httpx` calls. High-volume deployments would need async or queued messaging.
- **Fixed scoring weights**: The scoring formula weights are constants. A production system would make these configurable per buyer profile.

---

## Extension Ideas

- **Multi-seller bidding**: Send the same `IntentHello` to multiple sellers and compare `OfferHello` responses using the same scoring logic.
- **LLM-assisted rationale**: Use an LLM only for generating human-readable rationale text after the deterministic scoring has already made the decision.
- **Persistent state**: Replace the in-memory dict with a database (SQLite, PostgreSQL) for durable negotiation state.
- **Async protocol**: Implement WebSocket or message-queue (AMQP/Kafka) transport for real-time multi-agent environments.
- **Configurable scoring profiles**: Allow buyers to upload their own scoring weight vectors as part of `BuyerPreferences`.
- **Seller strategy optimization**: Allow sellers to run simulations over many buyer profiles to find optimal bundle compositions.
- **Disclosure enforcement**: Add a middleware layer that rejects any `OfferHello` where disclosure flags are False unless a clarification round has occurred.

---

## Sequence Diagram

```mermaid
sequenceDiagram
    participant B as Buyer Agent
    participant S as Seller Agent (FastAPI)

    B->>S: POST /intent-hello (IntentHello)
    S-->>B: {status: acknowledged}

    B->>S: POST /offer-hello
    S-->>B: OfferHello (base + 3 extensions, disclosures=False)

    B->>S: POST /evaluate-offer (OfferHello)
    S-->>B: EvaluationResult (scores, clarification_needed=true)

    B->>S: POST /clarify (ClarificationRequest)
    S-->>B: ClarificationResponse (8 answers)

    B->>S: POST /finalize (EvaluationResult + ClarificationResponse)
    S-->>B: FinalSelection (accepted: payroll, tax_filing, audit_prep; rejected: financial_planning)
```
