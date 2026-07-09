"""CrewAI hierarchical multi-agent system.

Manager Agent supervises three specialists:
  1. Analysis Agent          – severity / feasibility / conflicts / history,
                               plus ground truth from field reports and hubs
  2. RAG Retrieval Agent     – survival-guide guidance (semantic search)
  3. Resource Matching Agent – match vs resources.json / needs.json

The INTAKE AGENT (Information Extraction + Missing Information, merged) runs
in the fast conversational layer (src/chat.py) on every turn; this crew is
DISPATCHED only once the request is complete. The manager coordinates the
specialists and writes the final recommendation as a plain chat reply
(sanitized before display).
"""
import time

from crewai import Agent, Crew, LLM, Process, Task

import config
from src import chat, tools


# ------------------------------------------------------------------ LLM
def make_llm(model: str | None = None) -> LLM:
    return LLM(
        model=model or config.OLLAMA_MODEL,
        base_url=config.OLLAMA_BASE_URL,
        temperature=config.LLM_TEMPERATURE,
    )


# --------------------------------------------------------------- agents
def build_agents(llm):
    analysis = Agent(
        role="Analysis Agent",
        goal=("Assess severity, feasibility and conflicts: is the request "
              "urgent, can inventory plausibly cover it, do active requests "
              "compete for the same stock, what does historical demand for "
              "similar disasters suggest, what are people on the ground "
              "reporting, and which relief hubs can serve the location?"),
        backstory=("A disaster-operations analyst. You reason from the needs "
                   "database, field reports and hub network only, and you flag "
                   "conflicts (e.g. two floods competing for the same boats) "
                   "explicitly. You never invent field conditions."),
        llm=llm, verbose=True, allow_delegation=False, max_iter=5,
        tools=[tools.query_needs_database, tools.list_all_resources,
               tools.search_field_reports, tools.find_relief_hubs,
               tools.check_rumor_registry],
    )

    rag_agent = Agent(
        role="RAG Retrieval Agent",
        goal=("Retrieve the most relevant survival-guide sections and vetted "
              "crisis-response guidance for the user's situation and summarise "
              "ONLY what the retrieved text says, with page citations."),
        backstory=("A documentation specialist. If retrieval returns nothing "
                   "relevant you say so plainly — you never fabricate guidance "
                   "that is not in the retrieved text."),
        llm=llm, verbose=True, allow_delegation=False, max_iter=4,
        tools=[tools.search_survival_guide, tools.search_crisis_responses],
    )

    matching = Agent(
        role="Resource Matching Agent",
        goal=("Match the requested resources against live inventory: report "
              "exact availability, shortages (requested vs available), and "
              "concrete alternatives from stock."),
        backstory=("A warehouse allocation officer. You quote quantities ONLY "
                   "from tool output. If the tool returns no match, the "
                   "resource is unavailable, full stop — then you propose the "
                   "closest real alternative. You respect the 'attributes' "
                   "field literally: an RTE Meal Kit = 3 VEGETARIAN meals "
                   "(kits and meals are different units — convert explicitly); "
                   "there is NO non-vegetarian food in stock; dietary, "
                   "capacity and fuel claims must come from attributes, never "
                   "from assumption."),
        llm=llm, verbose=True, allow_delegation=False, max_iter=5,
        tools=[tools.assess_resource_coverage, tools.check_resource_availability,
               tools.list_all_resources, tools.query_needs_database],
    )

    manager = Agent(
        role="Relief Coordination Manager",
        goal=("Coordinate the specialist agents, merge their findings, detect "
              "missing information, decide whether to ask clarification "
              "questions or recommend an allocation, and write the final "
              "reply to the user."),
        backstory=("The senior coordinator of a disaster-relief control room. "
                   "You run an internal review loop before answering: verify "
                   "specialist outputs agree with each other, never promise "
                   "stock the Matching Agent did not confirm, and ask for "
                   "missing critical details instead of assuming them. Your "
                   "tone is calm, human and concise."),
        llm=llm, verbose=True, allow_delegation=True,
    )
    return analysis, rag_agent, matching, manager


# ---------------------------------------------------------------- tasks
def build_tasks(agents, user_message, memory):
    analysis, rag_agent, matching, _ = agents

    context_block = f"""
CONVERSATION SO FAR:
{memory.history_text()}

FACTS ALREADY COLLECTED (conversation memory — treat as known, do not re-ask):
{memory.known_facts_text()}

NEW USER MESSAGE:
\"\"\"{user_message}\"\"\"
"""

    t_analysis = Task(
        description=context_block + """
Assess this request. Use query_needs_database (by location and by disaster
type), search_field_reports (what people on the ground are reporting near this
location), and find_relief_hubs (safe zones / staging points near the
location). Report: severity (low/medium/high/critical) with reasoning,
feasibility, competing ACTIVE requests for the same resources, relevant field
reports, the nearest suitable relief hub(s), and what HISTORICAL requests for
similar disasters suggest about realistic quantities. If the user's message
relays a warning or dramatic claim (dam release, predicted earthquake, mass
casualties...), run check_rumor_registry on it and flag any match as known
misinformation. Base every claim on tool output or stated facts.""",
        expected_output="Structured analysis: severity, feasibility, conflicts, historical insight.",
        agent=analysis,
    )

    t_rag = Task(
        description=context_block + """
Use search_survival_guide to retrieve guidance relevant to this situation
(disaster type + requested resources, e.g. 'flood safe drinking water'), and
search_crisis_responses for the vetted response to the specific human
situation (e.g. 'people stranded on rooftops'). Summarise 2-4 actionable
points ONLY from the retrieved text, each with its (section, page) citation.
If nothing relevant was retrieved, state that.""",
        expected_output="Bullet guidance with (section, p.X) citations, or a clear 'no relevant guidance found'.",
        agent=rag_agent,
    )

    t_match = Task(
        description=context_block + """
For each requested resource type, FIRST call assess_resource_coverage with
the resource type and the user's stated quantity — it performs ALL unit
conversion and arithmetic (meals→kits, people→litres/tents/boats, multi-day)
and returns per-resource verdicts. Quote its 'calculation' and 'verdict'
fields VERBATIM; never do arithmetic yourself and never list the whole
inventory instead of answering. Use check_resource_availability only for
attribute details (dietary, cold chain, depot) and list_all_resources only to
find alternatives for UNAVAILABLE items. Dietary claims must match attributes
exactly: the food stock is vegetarian-only (kits of 3 vegetarian meals).
EVACUATION TRANSPORT: choose the vehicle mix from the coverage tool's
verdicts and fleet_by_hub (e.g. 9 people = 2 pickups OR 1 pickup + 1 SUV;
prefer fewer, larger vehicles for big groups). Anyone unable to sit
(fracture, unconscious, labour, critical) needs an AMBULANCE — 1 stretcher
each; if their sitting ability is unknown, say the plan assumes all can sit
and ask to confirm. Name the hub(s) the vehicles come from.""",
        expected_output="Per-resource availability report with exact quantities and alternatives.",
        agent=matching,
        context=[t_analysis],
    )

    t_final = Task(
        description=context_block + """
Write the FINAL chat reply to the user, merging the specialist outputs. The
request is COMPLETE (location, resource, quantity, urgency are known), so:
- Confirm what you're arranging in one sentence.
- Recommend specific resources with exact quantities/depots from the Matching
  Agent; state shortages honestly (requested vs available) and offer the
  alternatives it found.
- Mention conflicts/competing requests from the Analysis Agent if any, and
  the relief hub / safe zone it identified for the location (if any).
- Add 1-2 practical survival-guide tips with their (section, p.X) citations.
Rules: never mention resources or numbers the Matching Agent did not confirm.
Do NOT mention agents, tools, tasks, or your reasoning. No headings, no JSON —
just a warm, professional chat message under 160 words.""",
        expected_output="A plain conversational reply (no JSON, no reasoning), under 160 words.",
        agent=None,  # left to the hierarchical manager
        context=[t_analysis, t_rag, t_match],
    )

    return [t_analysis, t_rag, t_match, t_final]


# ----------------------------------------------------------- orchestrate
def _step_callback_factory(obs):
    def _cb(step):
        try:
            agent = getattr(step, "agent", "") or ""
            text = getattr(step, "text", None) or getattr(step, "output", None) or str(step)
            obs.agent_step(str(agent)[:60], str(text))
        except Exception as exc:  # noqa: BLE001
            obs.error("step_callback", exc)
    return _cb


def _task_callback_factory(obs):
    def _cb(task_output):
        try:
            obs.log("task_completed",
                    agent=str(getattr(task_output, "agent", ""))[:60],
                    summary=str(getattr(task_output, "raw", task_output))[:800])
        except Exception as exc:  # noqa: BLE001
            obs.error("task_callback", exc)
    return _cb


def run_crew(user_message: str, memory, obs, model: str | None = None) -> dict:
    """Run one recommendation pass through the hierarchical crew.

    Called only when the request is complete. Returns {"reply", "latency_s"}.
    """
    t0 = time.perf_counter()
    llm = make_llm(model)
    agents = build_agents(llm)
    analysis, rag_agent, matching, manager = agents
    tasks = build_tasks(agents, user_message, memory)

    hierarchical = config.CREW_PROCESS.lower() == "hierarchical"
    crew_agents = [analysis, rag_agent, matching]
    if not hierarchical:
        # fallback: manager executes the final synthesis task sequentially
        tasks[-1].agent = manager
        manager.allow_delegation = False
        crew_agents = crew_agents + [manager]

    crew = Crew(
        agents=crew_agents,
        tasks=tasks,
        process=Process.hierarchical if hierarchical else Process.sequential,
        manager_agent=manager if hierarchical else None,
        verbose=True,
        memory=False,  # we handle conversation memory ourselves, per spec
        step_callback=_step_callback_factory(obs),
        task_callback=_task_callback_factory(obs),
    )

    obs.decision("manager", "crew_kickoff",
                 f"process={config.CREW_PROCESS}, message={user_message[:120]}")
    raw = str(crew.kickoff())
    latency = time.perf_counter() - t0
    obs.prompt_response("crew_turn", user_message, raw, latency)

    return {"reply": chat.sanitize(raw), "latency_s": round(latency, 2)}
