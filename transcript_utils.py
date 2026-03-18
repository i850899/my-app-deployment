"""
Console pretty-printing and transcript persistence utilities.
Uses rich for readable, colour-coded output.
"""
from __future__ import annotations

import json
import os
from datetime import datetime
from typing import Any

from rich.console import Console
from rich.panel import Panel
from rich.syntax import Syntax
from rich.table import Table
from rich import box

console = Console()

TOTAL_STEPS = 6


def step_header(step: int, description: str) -> None:
    """Print a prominent step marker."""
    console.rule(f"[bold cyan][{step}/{TOTAL_STEPS}] {description}[/bold cyan]")


def pretty_json(data: Any, title: str = "") -> None:
    """Pretty-print a dict/model as highlighted JSON."""
    raw = json.dumps(data if isinstance(data, dict) else data, indent=2, default=str)
    syntax = Syntax(raw, "json", theme="monokai", line_numbers=False)
    panel = Panel(syntax, title=f"[bold yellow]{title}[/bold yellow]", border_style="dim")
    console.print(panel)


def score_table(extensions: list[dict]) -> None:
    """Print a compact score summary table for bundle extensions."""
    table = Table(
        title="Extension Score Breakdown",
        box=box.SIMPLE_HEAD,
        show_header=True,
        header_style="bold magenta",
    )
    table.add_column("Service", style="cyan", no_wrap=True)
    table.add_column("adj", justify="right")
    table.add_column("risk", justify="right")
    table.add_column("time", justify="right")
    table.add_column("-lock", justify="right")
    table.add_column("-fcost", justify="right")
    table.add_column("-irrel", justify="right")
    table.add_column("overall", justify="right", style="bold")
    table.add_column("status", style="bold")

    STATUS_COLOURS = {
        "accepted": "green",
        "rejected": "red",
        "clarification_needed": "yellow",
    }

    for ext in extensions:
        status = ext.get("status", "")
        colour = STATUS_COLOURS.get(status, "white")
        table.add_row(
            ext.get("service", ""),
            f"{ext.get('adjacent_benefit', 0):.3f}",
            f"{ext.get('risk_reduction', 0):.3f}",
            f"{ext.get('time_savings', 0):.3f}",
            f"{ext.get('lock_in_penalty', 0):.3f}",
            f"{ext.get('future_cost_penalty', 0):.3f}",
            f"{ext.get('irrelevance_penalty', 0):.3f}",
            f"{ext.get('overall_score', 0):.3f}",
            f"[{colour}]{status}[/{colour}]",
        )
    console.print(table)


def save_transcript(negotiation_id: str, steps: list[dict], directory: str = "transcripts") -> str:
    """
    Persist all negotiation steps to a JSON transcript file.
    Returns the file path.
    """
    os.makedirs(directory, exist_ok=True)
    filename = f"{negotiation_id}-transcript.json"
    path = os.path.join(directory, filename)
    transcript = {
        "negotiation_id": negotiation_id,
        "generated_at": datetime.utcnow().isoformat() + "Z",
        "steps": steps,
    }
    with open(path, "w") as f:
        json.dump(transcript, f, indent=2, default=str)
    return path
