"""Fast recommendation path — tools + one Ollama synthesis (no CrewAI loop).

Used by default because the full CrewAI crew is slow on local CPU Ollama.
The Agents tab still receives the same observability events.
"""
from __future__ import annotations

import json
import re
import time
from typing import Callable

import config
from src import chat, tools


def _step(obs, on_step: Callable[[str], None] | None, msg: str) -> None:
    obs.decision("recommend", msg)
    if on_step:
        on_step(msg)


def _resource_checks(resource_type: str, quantity: str) -> list[tuple[str, str]]:
    """Map a compound request to inventory tool calls."""
    rt = (resource_type or "").lower()
    q = (quantity or "").lower()
    checks: list[tuple[str, str]] = []

    def add(kind: str) -> None:
        if (kind, quantity) not in checks:
            checks.append((kind, quantity))

    if any(w in rt or w in q for w in ("bed", "cot", "stretcher")):
        add("beds")
    if any(w in rt or w in q for w in ("meal", "food", "ration", "kit")):
        add("food")
    if any(w in rt or w in q for w in ("water", "litre", "liter", "drinking")):
        add("water")
    if any(w in rt or w in q for w in ("medicine", "medical", "first aid", "ors")):
        add("medicine")
    if any(w in rt or w in q for w in ("blanket", "shelter", "tent")):
        add("shelter")
    if any(w in rt or w in q for w in ("boat", "rescue")):
        add("boat")
    if any(w in rt or w in q for w in ("vehicle", "truck", "transport", "evacuat")):
        add("vehicle")

    if not checks:
        head = re.split(r"[,;/]| and ", rt, maxsplit=1)[0].strip() or "supplies"
        add(head)
    return checks


_SYNTH_SYSTEM = """You are a disaster-relief coordinator writing the final chat \
reply. Merge ONLY the evidence blocks below — never invent stock figures, \
depots, or dietary options.
Rules:
- Confirm what you are arranging in one sentence.
- Quote exact availability / shortages from INVENTORY COVERAGE (verdict fields).
- Add 1 practical tip from SURVIVAL GUIDE if relevant, with (section) citation.
- Mention competing requests from NEEDS CHECK if any.
- Warm, professional, under 160 words. No headings, JSON, or agent talk."""


def run_fast(
    user_message: str,
    memory,
    obs,
    kb,
    model: str | None = None,
    on_step: Callable[[str], None] | None = None,
) -> dict:
    """Deterministic tools + one Ollama call. Returns {reply, latency_s}."""
    t0 = time.perf_counter()
    tools.bind(kb, obs)

    slots = memory.slots
    location = slots.get("location", "")
    resource_type = slots.get("resource_type", "")
    quantity = slots.get("quantity", "")
    urgency = slots.get("urgency", "")

    _step(obs, on_step, f"Checking active requests near **{location}**…")
    needs = tools.query_needs_database.run(location or user_message[:80])

    coverage_blocks: list[str] = []
    for kind, qty in _resource_checks(resource_type, quantity):
        _step(obs, on_step, f"Matching inventory for **{kind}** ({qty})…")
        coverage_blocks.append(
            tools.assess_resource_coverage.run(resource_type=kind, quantity=qty)
        )

    _step(obs, on_step, "Searching survival guide for relevant guidance…")
    guide_query = f"{resource_type} {location} {user_message[:120]}"
    guide = kb.retrieve_as_text(guide_query, source="guide")

    _step(obs, on_step, "Looking up relief hubs near the location…")
    hubs = tools.find_relief_hubs.run(location or "all")

    evidence = f"""REQUEST:
location={location}
resource_type={resource_type}
quantity={quantity}
urgency={urgency}

NEEDS CHECK:
{needs}

INVENTORY COVERAGE:
{chr(10).join(coverage_blocks)}

RELIEF HUBS:
{hubs}

SURVIVAL GUIDE (use only if relevant):
{guide or '(no relevant guide section retrieved)'}
"""

    _step(obs, on_step, "Writing your recommendation (one Ollama call)…")
    messages = [
        {"role": "system", "content": _SYNTH_SYSTEM},
        {"role": "user", "content": evidence},
    ]
    try:
        raw = chat._ollama_chat(messages, model=model, temperature=0.25)
    except Exception as exc:  # noqa: BLE001
        obs.error("recommend", exc)
        raise

    latency = time.perf_counter() - t0
    obs.prompt_response("recommend", user_message, raw, latency)
    _step(obs, on_step, f"Done in **{latency:.0f}s**.")
    return {"reply": chat.sanitize(raw), "latency_s": round(latency, 1)}
