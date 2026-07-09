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
import concurrent.futures
import time

from crewai import Agent, Crew, LLM, Process, Task

import config
from src import chat, tools


class CrewTimeoutError(TimeoutError):
    """Raised when the crew exceeds CREW_TIMEOUT_S."""


# ------------------------------------------------------------------ LLM
def make_llm(model: str | None = None) -> LLM:
    return LLM(
        model=model or config.OLLAMA_MODEL,
        base_url=config.OLLAMA_BASE_URL,
        temperature=config.LLM_TEMPERATURE,
    )


# --------------------------------------------------------------- agents
def build_agents(llm):
    max_iter = max(1, config.CREW_MAX_ITER)
    rag_iter = max(1, config.CREW_RAG_MAX_ITER)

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
                   "explicitly. You never invent field conditions. Call at most "
                   "2 tools, then answer — do not keep searching."),
        llm=llm, verbose=True, allow_delegation=False, max_iter=max_iter,
        tools=[tools.query_needs_database, tools.list_all_resources,
               tools.search_field_reports, tools.find_relief_hubs,
               tools.check_rumor_registry],
    )

    rag_agent = Agent(
        role="RAG Retrieval Agent",
        goal=("Retrieve the most relevant survival-guide sections and vetted "
              "crisis-response guidance for the user's situation and summarise "
              "ONLY what the retrieved text says, with page citations."),
        backstory=("A documentation specialist. Call search_survival_guide "
                   "ONCE with a short query (disaster type + need). Optionally "
                   "call search_crisis_responses once. Then stop and summarise. "
                   "Never re-query with slight rephrasings. If retrieval is "
                   "weak, say so — never fabricate guidance."),
        llm=llm, verbose=True, allow_delegation=False, max_iter=rag_iter,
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
                   "from assumption. For multi-item requests, call "
                   "assess_resource_coverage once per item, then finish."),
        llm=llm, verbose=True, allow_delegation=False, max_iter=max_iter,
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
Assess this request quickly. Prefer at most TWO tool calls total, e.g.
query_needs_database once and find_relief_hubs once. Skip optional tools
unless clearly needed. Report: severity (low/medium/high/critical),
feasibility, competing ACTIVE requests, nearest hub(s) if found, and any
historical demand insight. If the message relays a dramatic unverified claim
(dam release, predicted quake...), optionally run check_rumor_registry once.
Base every claim on tool output or stated facts. Do not keep searching.""",
        expected_output="Structured analysis: severity, feasibility, conflicts, historical insight.",
        agent=analysis,
    )

    t_rag = Task(
        description=context_block + """
Call search_survival_guide EXACTLY ONCE with a short query of disaster type +
need (e.g. 'earthquake shelter food'). Optionally call search_crisis_responses
ONCE for the human situation. Then STOP — do not rephrase and search again.
Summarise 2-4 actionable points ONLY from retrieved text, each with
(section, page). If nothing relevant, say so.""",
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


def run_crew(user_message: str, memory, obs, model: str | None = None,
             on_progress=None) -> dict:
    """Run one recommendation pass through the hierarchical crew.

    Called only when the request is complete. Returns {"reply", "latency_s"}.
    on_progress(new_events, elapsed_s) is called while the crew runs so the
    Streamlit status box can show live steps.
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
                 f"process={config.CREW_PROCESS}, timeout={config.CREW_TIMEOUT_S}s, "
                 f"message={user_message[:120]}")

    def _kickoff():
        return str(crew.kickoff())

    seen = 0
    deadline = t0 + config.CREW_TIMEOUT_S
    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
        fut = pool.submit(_kickoff)
        while not fut.done():
            if time.perf_counter() > deadline:
                obs.error("crew_turn",
                          TimeoutError(f"crew exceeded {config.CREW_TIMEOUT_S}s"))
                raise CrewTimeoutError(
                    f"The response crew exceeded {config.CREW_TIMEOUT_S}s without "
                    "finishing. Try again, or switch to a smaller/faster Ollama "
                    "model in Controls."
                )
            if on_progress:
                batch = obs.events[seen:]
                if batch:
                    on_progress(batch, time.perf_counter() - t0)
                    seen = len(obs.events)
            time.sleep(0.35)
        try:
            raw = fut.result(timeout=1)
        except concurrent.futures.TimeoutError as exc:
            obs.error("crew_turn",
                      TimeoutError(f"crew exceeded {config.CREW_TIMEOUT_S}s"))
            raise CrewTimeoutError(
                f"The response crew exceeded {config.CREW_TIMEOUT_S}s without "
                "finishing. Try again, or switch to a smaller/faster Ollama "
                "model in Controls."
            ) from exc

    if on_progress and seen < len(obs.events):
        on_progress(obs.events[seen:], time.perf_counter() - t0)

    latency = time.perf_counter() - t0
    obs.prompt_response("crew_turn", user_message, raw, latency)

    return {"reply": chat.sanitize(raw), "latency_s": round(latency, 2)}
