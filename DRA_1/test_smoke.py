"""Smoke test — verifies every component EXCEPT the LLM call.

Run:  python test_smoke.py
"""
import json
import sys

import config

FAIL = 0


def check(name, fn):
    global FAIL
    try:
        fn()
        print(f"  PASS  {name}")
    except Exception as exc:  # noqa: BLE001
        FAIL += 1
        print(f"  FAIL  {name} -> {type(exc).__name__}: {exc}")


def datasets():
    res = json.loads(config.RESOURCES_PATH.read_text(encoding="utf-8"))
    needs = json.loads(config.NEEDS_PATH.read_text(encoding="utf-8"))
    assert len(res["resources"]) >= 15
    assert needs["active_requests"] and needs["historical_requests"]


def memory_module():
    from src.memory import ConversationMemory
    m = ConversationMemory()
    m.update_slots({"location": "Guwahati", "quantity": "500", "urgency": None})
    assert m.slots == {"location": "Guwahati", "quantity": "500"}
    assert "resource_type" in m.missing_critical()


def guardrails_module():
    from src.guardrails import is_in_domain, validate_reply
    from src.memory import ConversationMemory
    m = ConversationMemory()
    # input gate: disaster messages pass, off-topic blocked
    assert is_in_domain("We need flood rescue boats", m)
    assert not is_in_domain("What's the best pizza recipe?", m)
    # output gate: verified stock passes clean
    _, warns = validate_reply("We have 25000 litres of bottled drinking water.")
    assert warns == []
    # output gate: dietary hallucination caught + corrected
    fixed, warns2 = validate_reply("We can send 500 chicken meal packets today.")
    assert warns2, "dietary guardrail failed to fire"
    assert "vegetarian" in fixed


def coverage_math():
    from src import tools
    # 5000 meals is NOT a multiple of 3 -> must round UP to 1667 kits
    out = tools.assess_resource_coverage.run(
        resource_type="food", quantity="5000 meals")
    assert "1667" in out and "AVAILABLE" in out
    # shortage is computed exactly, not hand-waved
    out2 = tools.assess_resource_coverage.run(
        resource_type="water", quantity="40000 people for 2 days")
    assert "SHORTAGE" in out2
    # tents: 100 people / 6 per tent = 17 tents
    out3 = tools.assess_resource_coverage.run(
        resource_type="shelter", quantity="100 people")
    assert "17" in out3
    # evacuation: "9 of us" in pickups (6 seats) -> 2 vehicles, with hub fleet
    out4 = tools.assess_resource_coverage.run(
        resource_type="pickup", quantity="9 of us")
    assert "2 vehicles" in out4 and "fleet_by_hub" in out4
    # beds: 300 people -> 300 cots
    out5 = tools.assess_resource_coverage.run(
        resource_type="beds", quantity="300 people")
    assert "300" in out5


def tools_module():
    from src import tools
    out = tools.check_resource_availability.run("boat")
    assert "Inflatable" in out
    out2 = tools.query_needs_database.run("flood")
    assert "REQ-1041" in out2
    out3 = tools.find_relief_hubs.run("Rishikesh")
    assert "H001" in out3 or "Rishikesh" in out3


def intake_parser():
    from src.chat import _parse_intake
    extracted, clarify = _parse_intake(
        '{"extracted": {"location": "Rishikesh", "quantity": null}, '
        '"clarify": "How urgent is this?"}')
    assert extracted["location"] == "Rishikesh"
    assert clarify == "How urgent is this?"
    extracted2, clarify2 = _parse_intake("no json here")
    assert extracted2 == {} and clarify2 is None


def rag_index():
    from src.rag import KnowledgeBase
    kb = KnowledgeBase()
    hits = kb.retrieve("what to do during a flood", source="guide")
    assert hits, "no guide chunks retrieved — check data/survival_guide.md"
    print(f"        ({kb.col.count()} docs in ChromaDB; top guide hit "
          f"'{hits[0]['section']}' score {hits[0]['score']})")
    reports = kb.retrieve("people stranded need boats", source="field_reports")
    assert reports, "no field reports retrieved — check disaster_tweets_sample.csv"


def sanitizer():
    from src.chat import sanitize, smalltalk
    from src.memory import ConversationMemory
    noisy = ("Thought: I should check inventory.\n"
             "I now can give a great answer.\n"
             "Final Answer: We can send 12 boats from Chennai.")
    assert sanitize(noisy) == "We can send 12 boats from Chennai."
    assert sanitize('{"reply": "Hello there"}') == "Hello there"
    assert smalltalk("thanks!", ConversationMemory()) is not None


def crew_imports():
    from src.crew import build_agents, build_tasks, make_llm  # noqa: F401


print("Smoke test")
check("datasets valid", datasets)
check("conversation memory", memory_module)
check("guardrails (domain gate + dietary correction)", guardrails_module)
check("deterministic coverage math (meals/kits, people/litres)", coverage_math)
check("crewai tools over datasets + hubs", tools_module)
check("reply sanitizer + smalltalk", sanitizer)
check("intake agent JSON parser", intake_parser)
check("ChromaDB knowledge base (guide + field reports)", rag_index)
check("crew module imports", crew_imports)
print("All good — run: streamlit run app.py" if FAIL == 0
      else f"{FAIL} check(s) failed.")
sys.exit(1 if FAIL else 0)
