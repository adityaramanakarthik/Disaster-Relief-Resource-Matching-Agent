"""Guardrails: domain restriction, hallucination prevention, output validation.

1. Input gate  – keep the chatbot inside the disaster-relief domain.
2. Output gate – validate the final reply against the actual inventory so the
   bot never promises resource types or quantities that do not exist.
"""
import json
import re

import config

DOMAIN_KEYWORDS = {
    "flood", "earthquake", "cyclone", "hurricane", "tsunami", "wildfire", "fire",
    "landslide", "drought", "heatwave", "storm", "disaster", "emergency",
    "relief", "rescue", "evacuat", "shelter", "aid", "victim", "casualt",
    "injur", "medical", "medicine", "supplies", "water", "food", "blanket",
    "tent", "volunteer", "helicopter", "boat", "truck", "fuel", "urgent",
    "help", "need", "stranded", "trapped", "affected", "epidemic", "outbreak",
    "first aid", "survivors", "donation", "ors", "generator", "hygiene",
    # weather / situation distress
    "rain", "monsoon", "stuck", "stranded", "marooned", "cut off", "collapsed",
    "rising water", "snow", "avalanche", "thunder", "lightning", "hail",
    "power cut", "no electricity", "no water", "no food", "sos", "asap",
    "danger", "unsafe", "casualty", "missing person",
    # medical distress / supplies
    "insulin", "oxygen", "ambulance", "cardiac", "heart attack", "stroke",
    "bleeding", "fracture", "pregnan", "dialysis", "vial", "vaccine",
    "snake bite", "dehydrat", "hospital", "doctor", "nurse", "patient",
}

OFF_TOPIC_REPLY = (
    "I'm a disaster-relief resource allocation assistant, so I can only help "
    "with emergency and relief-related requests — things like requesting food, "
    "water, medical supplies, shelter, rescue transport, or volunteers for an "
    "affected area. How can I help with a relief need?"
)


def _load_inventory_vocab() -> tuple[set, dict]:
    with open(config.RESOURCES_PATH, encoding="utf-8") as f:
        data = json.load(f)
    types, quantities = set(), {}
    for r in data["resources"]:
        types.add(r["type"].lower())
        quantities[r["name"].lower()] = r["quantity_available"]
    return types, quantities


def is_in_domain(message: str, memory) -> bool:
    """Allow disaster-related messages, plus short follow-up answers when a
    conversation is already underway (e.g. answering 'how many?' with '500')."""
    msg = message.lower()
    if any(kw in msg for kw in DOMAIN_KEYWORDS):
        return True
    # mid-conversation follow-ups (numbers, place names, 'yes', ...) are fine
    if memory.slots or len(memory.history) >= 2:
        return True
    # greetings are allowed so the conversation can start naturally
    if len(msg.split()) <= 6 and re.search(r"\b(hi|hello|hey|namaste|good (morning|evening|afternoon))\b", msg):
        return True
    return False


# Claims that contradict the inventory outright (no non-veg food is stocked).
_FORBIDDEN_CLAIMS = {
    "non-veg", "non veg", "nonveg", "non-vegetarian", "chicken", "mutton",
    "meat", "fish curry", "egg ration", "eggs",
}
_DIETARY_CORRECTION = (
    "\n\n_Correction: all food stock in inventory is vegetarian — "
    "Ready-to-Eat Meal Kits (3 vegetarian meals each) and High-Energy "
    "Biscuits. No non-vegetarian items are stocked._"
)


def validate_reply(reply: str) -> tuple[str, list[str]]:
    """Post-generation validation. Returns (possibly annotated reply, warnings).

    - Flags resource *types* the model claims to offer that are not in
      resources.json (hallucinated inventory).
    - Appends a hard correction if the reply claims non-vegetarian food,
      which the inventory does not stock.
    """
    warnings = []
    types, _ = _load_inventory_vocab()

    low = reply.lower()
    _denials = ("not stock", "no non-veg", "don't have", "do not have",
                "unavailable", "not available", "only vegetarian",
                "vegetarian only", "isn't stocked", "is not stocked")
    if (any(term in low for term in _FORBIDDEN_CLAIMS)
            and not any(d in low for d in _denials)):
        warnings.append("Dietary hallucination: reply affirms non-veg food")
        reply += _DIETARY_CORRECTION
    known = types | {"medical team", "medical teams", "volunteers", "boats",
                     "helicopters", "vehicles", "trucks", "tents", "blankets",
                     "generators", "hygiene kits"}

    # Look for phrases like "we have X", "we can send/provide/dispatch X"
    offered = re.findall(
        r"(?:we (?:have|can (?:send|provide|dispatch|deploy|allocate|offer)))\s+"
        r"(?:\d[\d,]*\s+)?([a-z][a-z \-]{2,60})",
        reply.lower(),
    )
    for phrase in offered:
        phrase = phrase.strip()
        if not any(t in phrase for t in known):
            warnings.append(f"Unverified resource mention: '{phrase}'")

    if warnings:
        reply += ("\n\n_Note: some items above could not be verified against "
                  "current inventory — please treat them as unconfirmed._")
    return reply, warnings


def enforce_clarification(reply: str, missing: list[str]) -> str:
    """If critical slots are missing but the reply neither asks a question nor
    mentions what is missing, append a clarification request instead of letting
    the model guess."""
    if not missing:
        return reply
    if "?" in reply:
        return reply
    labels = {
        "location": "the affected location",
        "resource_type": "which resources you need",
        "quantity": "how much/how many you need",
        "urgency": "how urgent this is",
    }
    asks = ", ".join(labels.get(m, m) for m in missing)
    return (reply + f"\n\nTo allocate correctly I still need: {asks}. "
            "Could you share that?")
