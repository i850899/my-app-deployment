"""
Full end-to-end demo: starts the FastAPI server in a subprocess,
runs all 6 negotiation steps, prints a readable transcript, and
saves it to transcripts/demo-001-transcript.json.

Usage:
    python demo_run.py
"""
from __future__ import annotations

import json
import subprocess
import sys
import time

from rich.console import Console

from client import (
    evaluate_offer,
    finalize,
    request_clarification,
    request_offer,
    send_intent_hello,
)
from models import (
    AdjacentNeedsPolicy,
    BuyerPreferences,
    BusinessSize,
    IntentConstraints,
    IntentHello,
)
from transcript_utils import (
    console,
    pretty_json,
    save_transcript,
    score_table,
    step_header,
)

NEGOTIATION_ID = "demo-001"
BASE_URL = "http://127.0.0.1:8000"
SERVER_STARTUP_WAIT = 2.5  # seconds


def wait_for_server(url: str, retries: int = 12, delay: float = 0.5) -> None:
    """Poll /health until the server is ready."""
    import httpx
    for _ in range(retries):
        try:
            r = httpx.get(f"{url}/health", timeout=2.0)
            if r.status_code == 200:
                return
        except Exception:
            pass
        time.sleep(delay)
    raise RuntimeError("Server did not start in time")


def run_demo() -> None:
    steps: list[dict] = []

    # -----------------------------------------------------------------------
    # Step 1 – Buyer sends IntentHello
    # -----------------------------------------------------------------------
    step_header(1, "Buyer sends IntentHello")
    intent = IntentHello(
        negotiation_id=NEGOTIATION_ID,
        intent="subscribe_payroll_accounting",
        constraints=IntentConstraints(
            max_monthly_price=150.0,
            business_size=BusinessSize.small,
            prefers_low_admin_overhead=True,
        ),
        preferences=BuyerPreferences(priority=["cost", "relevance", "risk_reduction"]),
        adjacent_needs_policy=AdjacentNeedsPolicy(
            allow_relevant_bundles=True,
            max_irrelevant_extras=1,
        ),
    )
    ack = send_intent_hello(intent, BASE_URL)
    pretty_json(intent.model_dump(), "IntentHello payload")
    console.print(f"  [green]✓ Server acknowledged:[/green] {ack['message']}\n")
    steps.append({"step": 1, "name": "IntentHello", "payload": intent.model_dump(), "response": ack})

    # -----------------------------------------------------------------------
    # Step 2 – Seller returns OfferHello
    # -----------------------------------------------------------------------
    step_header(2, "Seller returns OfferHello")
    offer = request_offer(NEGOTIATION_ID, BASE_URL)
    pretty_json(offer.model_dump(), "OfferHello payload")
    console.print(
        f"  [green]✓ Offer received:[/green] {offer.offer_id} "
        f"from {offer.provider_id} — "
        f"base price ${offer.base_match.monthly_price}/mo\n"
    )
    disc = offer.disclosures
    console.print(
        f"  [yellow]⚠ Disclosures incomplete:[/yellow] "
        f"future_pricing={disc.future_pricing_disclosed}, "
        f"service_limits={disc.service_limits_disclosed}, "
        f"renewal={disc.renewal_terms_disclosed}, "
        f"cancellation={disc.cancellation_terms_disclosed}\n"
    )
    steps.append({"step": 2, "name": "OfferHello", "payload": offer.model_dump()})

    # -----------------------------------------------------------------------
    # Step 3 – Buyer evaluates offer
    # -----------------------------------------------------------------------
    step_header(3, "Buyer evaluates offer")
    evaluation = evaluate_offer(NEGOTIATION_ID, offer, BASE_URL)

    base = evaluation.score_breakdown.base_service
    console.print(
        f"  Base service: [bold]{base.service}[/bold] "
        f"overall={base.overall_score:.3f} → [{('green' if base.status.value == 'accepted' else 'red')}]{base.status.value}[/]"
    )
    score_table([e.model_dump() for e in evaluation.score_breakdown.extensions])

    if evaluation.clarification_needed:
        console.print(
            f"  [yellow]⚠ Clarification needed for "
            f"{sum(1 for e in evaluation.score_breakdown.extensions if e.status.value == 'clarification_needed')} "
            f"extension(s)[/yellow]\n"
        )
    steps.append({"step": 3, "name": "EvaluateOffer", "result": evaluation.model_dump()})

    # -----------------------------------------------------------------------
    # Step 4 – Buyer requests clarification
    # -----------------------------------------------------------------------
    step_header(4, "Buyer requests clarification")
    questions = evaluation.clarification_questions
    for q in questions:
        console.print(f"  [cyan]?[/cyan] {q}")
    console.print()
    steps.append({"step": 4, "name": "ClarificationRequest", "questions": questions})

    # -----------------------------------------------------------------------
    # Step 5 – Seller responds to clarification
    # -----------------------------------------------------------------------
    step_header(5, "Seller responds to clarification")
    clarification = request_clarification(
        NEGOTIATION_ID, offer.offer_id, questions, BASE_URL
    )
    pretty_json(clarification.model_dump(), "ClarificationResponse payload")
    console.print(f"  [green]✓ {len(clarification.answers)} disclosure(s) provided\n[/green]")
    steps.append({"step": 5, "name": "ClarificationResponse", "payload": clarification.model_dump()})

    # -----------------------------------------------------------------------
    # Step 6 – Buyer finalizes selection
    # -----------------------------------------------------------------------
    step_header(6, "Buyer finalizes selection")
    selection = finalize(NEGOTIATION_ID, evaluation, clarification, BASE_URL)

    console.print(f"\n  [bold green]Accepted services:[/bold green]")
    for svc in selection.accepted_services:
        console.print(f"    [green]✓[/green] {svc}")
    console.print(f"\n  [bold red]Rejected services:[/bold red]")
    for svc in selection.rejected_services:
        console.print(f"    [red]✗[/red] {svc}")
    console.print(f"\n  [italic]{selection.final_rationale}[/italic]\n")
    steps.append({"step": 6, "name": "FinalSelection", "result": selection.model_dump()})

    # -----------------------------------------------------------------------
    # Save transcript
    # -----------------------------------------------------------------------
    path = save_transcript(NEGOTIATION_ID, steps)
    console.rule("[bold green]Demo complete[/bold green]")
    console.print(f"  Transcript saved → [underline]{path}[/underline]\n")


def main() -> None:
    console.rule("[bold blue]Agent-to-Agent Negotiation Demo[/bold blue]")
    console.print("  Starting FastAPI server…\n")

    server = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "server:app", "--host", "127.0.0.1", "--port", "8000", "--log-level", "error"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        wait_for_server(BASE_URL)
        console.print("  [green]✓ Server ready[/green]\n")
        run_demo()
    finally:
        server.terminate()
        server.wait()


if __name__ == "__main__":
    main()
