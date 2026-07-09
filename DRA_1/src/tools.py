"""CrewAI tools shared by the subordinate agents.

The tools read ONLY from the project's JSON datasets and the survival-guide
RAG index — agents cannot invent data sources. Every invocation is logged
through the observability layer.
"""
import json
import time

from crewai.tools import tool

import config

# Injected once at startup by crew.build_crew_context()
_CTX = {"rag": None, "obs": None}


def bind(rag, obs):
    _CTX["rag"] = rag
    _CTX["obs"] = obs


def _log(tool_name: str, args: dict, result: str, t0: float):
    if _CTX["obs"]:
        _CTX["obs"].tool_call(tool_name, args, result, time.perf_counter() - t0)


def _load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


# --------------------------------------------------------------------- tools
@tool("search_survival_guide")
def search_survival_guide(query: str) -> str:
    """Semantic search over the official Disaster Survival Guide. Use it to
    retrieve safety/response guidance relevant to the user's situation.
    Input: a natural-language query, e.g. 'flood evacuation safe water'."""
    t0 = time.perf_counter()
    result = _CTX["rag"].retrieve_as_text(query, source="guide")
    _log("search_survival_guide", {"query": query}, result, t0)
    return result


@tool("search_field_reports")
def search_field_reports(query: str) -> str:
    """Semantic search over ground-level field reports (verified disaster
    tweets) for situational awareness: who is stranded where, what people are
    asking for, local conditions. Input: natural-language query, e.g.
    'people needing insulin' or 'stranded rooftops Rishikesh'."""
    t0 = time.perf_counter()
    result = _CTX["rag"].retrieve_as_text(query, source="field_reports")
    _log("search_field_reports", {"query": query}, result, t0)
    return result


@tool("assess_resource_coverage")
def assess_resource_coverage(resource_type: str, quantity: str) -> str:
    """Deterministic calculator: computes whether inventory covers a requested
    quantity, INCLUDING all unit conversions (meals→kits, people→litres/tents/
    boats, multi-day needs). ALWAYS use this for any quantity comparison or
    conversion — never do the arithmetic yourself.
    Args: resource_type (e.g. 'food', 'water', 'shelter', 'boat');
    quantity as stated by the user (e.g. '5000 meals', '12000 litres',
    '600 people for 3 days')."""
    import math
    import re as _re
    t0 = time.perf_counter()

    q = quantity.lower().replace(",", "")
    # Pull (number, unit-ish token) pairs so "20 beds and 700 meal kits"
    # can pick the amount that matches resource_type.
    pairs = _re.findall(r"(\d+\.?\d*)\s*([a-z]+)?", q)
    if not pairs:
        return ("Could not parse a number from the requested quantity. "
                "Ask the user to restate the amount.")

    rt = resource_type.strip().lower().rstrip("s")
    n = float(pairs[0][0])
    for amount, unit_hint in pairs:
        hint = (unit_hint or "").lower()
        if not hint:
            continue
        if ("bed" in rt or rt == "cot") and hint.startswith("bed"):
            n = float(amount)
            break
        if rt in ("food", "meal", "kit", "ration") and hint.startswith(
                ("meal", "kit", "food", "ration")):
            n = float(amount)
            break
        if rt == "water" and hint.startswith(("water", "litre", "liter", "l")):
            n = float(amount)
            break
        if hint.startswith(rt) or rt.startswith(hint.rstrip("s")):
            n = float(amount)
            break

    days_m = _re.search(r"for\s+(\d+)\s*day", q)
    days = int(days_m.group(1)) if days_m else 1

    data = _load(config.RESOURCES_PATH)
    matches = [r for r in data["resources"]
               if rt in r["type"].lower() or rt in r["name"].lower()]
    if not matches:
        result = (f"NO INVENTORY MATCH for '{resource_type}'. It is NOT "
                  "available — say so and offer the closest alternative.")
        _log("assess_resource_coverage",
             {"resource_type": resource_type, "quantity": quantity}, result, t0)
        return result

    is_people = any(w in q for w in (
        "people", "person", "of us", "of them", "passenger", "evacuee",
        "member", "adult", "villagers", "family of", "patients"))
    # Only treat as meal-count when THIS resource is food — not when the
    # shared quantity string also mentions meal kits alongside beds/etc.
    foodish = rt in ("food", "meal", "kit", "ration")
    wants_meals = foodish and bool(_re.search(r"\bmeals?\b", q)) and not bool(
        _re.search(r"\b(?:meal\s+)?kits?\b", q))

    reports = []
    for r in matches:
        attrs = r.get("attributes", {})
        stock, unit = r["quantity_available"], r["unit"]
        needed, calc = None, ""

        if wants_meals and attrs.get("meals_per_kit"):
            per = attrs["meals_per_kit"]
            needed = math.ceil(n / per)
            calc = (f"{int(n)} meals ÷ {per} meals/kit = {needed} kits "
                    f"(rounded UP — {int(n)} is not a multiple of {per}"
                    f"{'' if n % per else ', exact'})")
        elif is_people and r["type"] == "water" and unit == "litres":
            needed = math.ceil(n * 4 * days)
            calc = f"{int(n)} people × 4 L/day × {days} day(s) = {needed} litres"
        elif is_people and attrs.get("meals_per_kit"):
            needed = math.ceil(n * days)
            calc = (f"{int(n)} people × 1 kit/person/day × {days} day(s) "
                    f"= {needed} kits")
        elif is_people and attrs.get("capacity_persons"):
            cap = attrs["capacity_persons"]
            needed = math.ceil(n / cap)
            calc = (f"{int(n)} people ÷ {cap} seats per "
                    f"{attrs.get('vehicle_class', unit.rstrip('s'))} "
                    f"= {needed} {unit} (rounded UP)")
        elif is_people and (attrs.get("persons_per_cot")
                            or attrs.get("persons_per_bed")):
            needed = math.ceil(n)
            calc = f"{int(n)} people × 1 {unit.rstrip('s')}/person = {needed} {unit}"
        elif is_people and attrs.get("stretchers"):
            needed = math.ceil(n / attrs["stretchers"])
            calc = (f"{int(n)} stretcher patient(s) ÷ {attrs['stretchers']} "
                    f"stretcher/ambulance = {needed} ambulances — CONFIRM how "
                    "many patients cannot sit; seated patients can use "
                    "ordinary vehicles instead")
        else:
            needed = math.ceil(n * days) if days > 1 else math.ceil(n)
            calc = f"requested {needed} {unit} (taken as already in stock units)"

        if needed <= stock:
            verdict = f"AVAILABLE — need {needed} {unit}, stock {stock} {unit}"
        else:
            verdict = (f"SHORTAGE — need {needed} {unit}, stock {stock} "
                       f"{unit}, short by {needed - stock} {unit}")
        report = {"resource": r["name"], "depot": r["depot"],
                  "calculation": calc, "verdict": verdict}
        if attrs.get("fleet_by_hub"):
            report["fleet_by_hub"] = attrs["fleet_by_hub"]
        if attrs.get("stretchers"):
            report["note"] = (f"each carries {attrs['stretchers']} stretcher + "
                              f"{attrs.get('seated_capacity', 0)} seated; "
                              f"intended for: {attrs.get('for', 'n/a')}")
        reports.append(report)

    result = json.dumps(reports, indent=1, ensure_ascii=False)
    _log("assess_resource_coverage",
         {"resource_type": resource_type, "quantity": quantity}, result, t0)
    return result


@tool("search_crisis_responses")
def search_crisis_responses(query: str) -> str:
    """Search the curated crisis-response Q&A dataset for the APPROPRIATE
    response to a crisis situation (trapped people, rising water, medical
    emergencies, missing persons, cold/wet shelters...). Returns vetted
    response guidance. Input: the situation, e.g. 'child severely dehydrated'."""
    t0 = time.perf_counter()
    result = _CTX["rag"].retrieve_as_text(query, source="crisis_qa")
    _log("search_crisis_responses", {"query": query}, result, t0)
    return result


@tool("check_rumor_registry")
def check_rumor_registry(claim: str) -> str:
    """Check a claim, warning or report against the registry of KNOWN FAKE
    NEWS patterns (landslide/fire/earthquake/flood warnings, fraud). If a
    match returns, the claim is a known rumor: correct it and cite official
    channels. Input: the claim, e.g. 'dam gates opened secretly tonight'."""
    t0 = time.perf_counter()
    result = _CTX["rag"].retrieve_as_text(claim, source="rumor_watch")
    _log("check_rumor_registry", {"claim": claim}, result, t0)
    return result


@tool("find_relief_hubs")
def find_relief_hubs(location: str) -> str:
    """Look up relief hubs / safe zones near a location from the hub network
    database. Returns hub id, name, type, capacity (persons), status and
    address. Use to suggest where beneficiaries should go or where to stage
    supplies. Input: a place name, e.g. 'Rishikesh' (use 'all' to list every
    hub)."""
    t0 = time.perf_counter()
    import csv as _csv
    if not config.HUBS_PATH.exists():
        return "Hub database not available (data/hubs.csv missing)."
    q = location.strip().lower()
    rows = []
    with open(config.HUBS_PATH, encoding="utf-8") as f:
        for row in _csv.DictReader(f):
            hay = f"{row['name']} {row['address']}".lower()
            if q in ("all", "") or q in hay:
                rows.append({k: row[k] for k in
                             ("hub_id", "name", "type", "capacity", "status",
                              "address", "parent_hub_id")})
    result = json.dumps(rows, indent=1) if rows else (
        f"NO HUB FOUND matching '{location}'. Do not invent hubs; suggest the "
        "nearest super_stockist from a broader search instead ('all').")
    _log("find_relief_hubs", {"location": location}, result, t0)
    return result


@tool("check_resource_availability")
def check_resource_availability(resource_type: str) -> str:
    """Check current inventory for a resource type (e.g. water, food, medicine,
    blankets, shelter, vehicle, boat, helicopter, volunteers, medical_team,
    fuel, hygiene, power). Returns matching stock records as JSON, or an empty
    list if nothing matches. Never assume stock that is not returned here."""
    t0 = time.perf_counter()
    q = resource_type.strip().lower().rstrip("s")
    data = _load(config.RESOURCES_PATH)
    matches = [
        r for r in data["resources"]
        if q in r["type"].lower() or q in r["name"].lower()
    ]
    result = json.dumps(matches, indent=1) if matches else (
        f"NO INVENTORY MATCH for '{resource_type}'. This resource type is NOT "
        "available — say so and suggest the closest alternative from inventory."
    )
    _log("check_resource_availability", {"resource_type": resource_type}, result, t0)
    return result


@tool("list_all_resources")
def list_all_resources(unused: str = "") -> str:
    """List a compact summary of ALL available resource stock (type, name,
    quantity, unit, depot). Use to find alternatives or give an overview."""
    t0 = time.perf_counter()
    data = _load(config.RESOURCES_PATH)
    lines = [
        f"- {r['type']}: {r['name']} — {r['quantity_available']} {r['unit']} @ {r['depot']}"
        for r in data["resources"]
    ]
    result = "\n".join(lines)
    _log("list_all_resources", {}, result[:300], t0)
    return result


@tool("query_needs_database")
def query_needs_database(location_or_disaster: str) -> str:
    """Look up ACTIVE and HISTORICAL relief requests by location or disaster
    type (e.g. 'Guwahati' or 'flood'). Use to assess existing demand, potential
    conflicts over the same stock, and historical quantities for similar events."""
    t0 = time.perf_counter()
    q = location_or_disaster.strip().lower()
    data = _load(config.NEEDS_PATH)

    def match(req):
        return (q in req["location"].lower() or q in req["disaster_type"].lower()
                or q in json.dumps(req["requested_resources"]).lower())

    active = [r for r in data["active_requests"] if match(r)]
    hist = [r for r in data["historical_requests"] if match(r)]
    result = json.dumps({"active_matches": active, "historical_matches": hist}, indent=1)
    if not active and not hist:
        result = f"No existing requests match '{location_or_disaster}'."
    _log("query_needs_database", {"query": location_or_disaster}, result, t0)
    return result
