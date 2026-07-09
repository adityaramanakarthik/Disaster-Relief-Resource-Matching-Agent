"""AI Disaster Relief Resource Allocation Agent — Streamlit chat UI.

Run:  streamlit run app.py
"""
import html

import streamlit as st
import streamlit.components.v1 as components

import config
from src.memory import ConversationMemory
from src.observability import ObservabilityLogger

# Heavy deps (crewai, sentence-transformers, chromadb) are imported lazily
# inside the chat turn so the page shell can render immediately.

HUB_HOME = "http://localhost:8080"
HUB_INDIVIDUALS = "http://localhost:8501"
HUB_ORGANIZATIONS = "http://localhost:5050"


def _nav_html(active: str = "individuals", compact: bool = False) -> str:
    """Same-tab nav. Streamlit strips onclick from st.markdown HTML, so this
    is rendered via components.html instead."""
    links = [
        ("home", HUB_HOME, "Home"),
        ("individuals", HUB_INDIVIDUALS, "Individuals"),
        ("organizations", HUB_ORGANIZATIONS, "Organizations"),
    ]
    parts = []
    for key, url, label in links:
        cls = ' class="here"' if key == active else ""
        parts.append(
            f'<a{cls} href="{url}" target="_self" '
            f'onclick="window.top.location.href=\'{url}\';return false;">{label}</a>'
        )
    margin = "0" if compact else "8px 0 14px"
    return f"""
<style>
  .app-nav {{ display:flex; flex-wrap:wrap; gap:8px; margin:{margin}; font-family: sans-serif; }}
  .app-nav a {{
    color:#1d6fd8; text-decoration:none; font-size:0.82rem; font-weight:600;
    padding:6px 10px; border-radius:6px; border:1px solid #c5dff5;
    background:rgba(255,255,255,0.85);
  }}
  .app-nav a.here {{
    color:#fff; background:linear-gradient(135deg,#3b9eff,#1d6fd8); border-color:transparent;
  }}
  .app-nav.dark a {{
    color:#7cc4ff; border-color:rgba(59,158,255,0.35); background:rgba(59,158,255,0.1);
  }}
  .app-nav.dark a.here {{
    color:#fff; background:linear-gradient(135deg,#3b9eff,#1d6fd8); border-color:transparent;
  }}
</style>
<div class="app-nav{' dark' if compact else ''}">{''.join(parts)}</div>
"""


def render_nav(*, sidebar: bool = False) -> None:
    components.html(
        _nav_html(active="individuals", compact=sidebar),
        height=48,
    )


st.set_page_config(
    page_title="Disaster Relief Agent",
    page_icon="⛑️",
    layout="wide",
    initial_sidebar_state="collapsed",
)

# Hide Streamlit chrome; keep main UI self-contained (no reliance on sidebar)
st.markdown("""
<style>
[data-testid="stToolbar"], [data-testid="stDecoration"],
.stAppDeployButton, #MainMenu, footer {visibility: hidden; height: 0;}
[data-testid="stSidebar"], [data-testid="stSidebarCollapsedControl"] {
  display: none !important;
}

.stApp {
  background:
    radial-gradient(ellipse 80% 50% at 10% 0%, rgba(59, 158, 255, 0.18) 0%, transparent 55%),
    radial-gradient(ellipse 60% 40% at 100% 10%, rgba(29, 111, 216, 0.12) 0%, transparent 50%),
    linear-gradient(180deg, #e8f4fc 0%, #f0f7ff 45%, #e6f1fb 100%);
}
h1, h2, h3 { color: #15304a !important; }
[data-testid="stChatMessage"] {
  background: rgba(255, 255, 255, 0.72);
  border: 1px solid #c5dff5;
  border-radius: 14px;
}
.agent-card {
  background: #e8f4fc;
  border: 1px solid #c5dff5;
  border-radius: 10px;
  padding: 10px 12px;
  margin-bottom: 8px;
  font-size: 0.88rem;
  line-height: 1.4;
  color: #15304a;
}
.agent-card .who {
  color: #1d6fd8;
  font-weight: 700;
  font-size: 0.78rem;
  letter-spacing: 0.04em;
  text-transform: uppercase;
  margin-bottom: 4px;
}
.agent-card .what { color: #15304a; }
.agent-card .meta {
  color: #64748b;
  font-size: 0.75rem;
  margin-top: 4px;
}
.status-pill {
  display: inline-block;
  padding: 3px 9px;
  border-radius: 999px;
  font-size: 0.75rem;
  font-weight: 700;
  background: rgba(59, 158, 255, 0.2);
  color: #1d6fd8;
}
.credit-line {
  font-size: 0.72rem !important;
  color: #64748b !important;
  line-height: 1.4;
  margin-top: 6px;
}
</style>
""", unsafe_allow_html=True)

AUTHORS_LINE = (
    "Authors: Aditya Ramana Karthik (155), Divyansh Kaushik (173), "
    "Ghanshyam Saraswat (109)"
)
ATTRIBUTION_LINE = (
    "Property of Aditya Ramana Karthik (155), Divyansh Kaushik (173), and "
    "Ghanshyam Saraswat (109), in partial fulfillment of the requirements of "
    "HIMSHIKHAR 2026 at IIT Mandi with MASAI SCHOOL."
)

WELCOME = {
    "role": "assistant",
    "content": ("Hello — I'm the disaster relief resource allocation "
                "assistant. Tell me what's happening and what you need "
                "(e.g. *\"We need medical supplies urgently in Rishikesh\"*)."),
}


# ------------------------------------------------------------ conversations
def new_conversation():
    st.session_state.convos.append({
        "title": "New conversation",
        "messages": [dict(WELCOME)],
        "memory": ConversationMemory(),   # independent per conversation (spec)
        "obs": ObservabilityLogger(),
    })
    st.session_state.cur = len(st.session_state.convos) - 1


if "convos" not in st.session_state:
    st.session_state.convos = []
    new_conversation()

convo = st.session_state.convos[st.session_state.cur]
memory: ConversationMemory = convo["memory"]
obs: ObservabilityLogger = convo["obs"]


@st.cache_resource(show_spinner="Indexing knowledge base (first run only)...")
def get_kb():
    from src.rag import KnowledgeBase
    return KnowledgeBase()


@st.cache_data(ttl=30)
def list_ollama_models() -> list[str]:
    """Models actually available on the local Ollama server."""
    import json as _json
    import urllib.request
    try:
        with urllib.request.urlopen(
                f"{config.OLLAMA_BASE_URL}/api/tags", timeout=3) as r:
            tags = _json.loads(r.read())
        return [m["name"] for m in tags.get("models", [])]
    except Exception:  # noqa: BLE001 — server down / unreachable
        return []


def _agent_name(raw: str) -> str:
    """Short display name from CrewAI agent string / role."""
    text = (raw or "agent").strip()
    for sep in ("\n", " — ", " - ", ":"):
        if sep in text:
            text = text.split(sep, 1)[0]
    return text[:48] or "agent"


def _esc(value) -> str:
    return html.escape(str(value or ""), quote=True)


def _agent_card(who: str, what: str, meta: str = "") -> None:
    meta_html = f'<div class="meta">{_esc(meta)}</div>' if meta else ""
    st.markdown(
        f'<div class="agent-card"><div class="who">{_esc(who)}</div>'
        f'<div class="what">{_esc(what)}</div>{meta_html}</div>',
        unsafe_allow_html=True,
    )


def _render_agent_feed(events: list[dict], limit: int = 40):
    """Timeline of crew work: who acted, tools used, handoffs to the manager."""
    crew_types = {
        "decision", "agent_step", "task_completed", "tool_call",
        "rag_retrieval", "prompt_response", "error",
    }
    relevant = [e for e in events if e.get("type") in crew_types]
    if not relevant:
        st.caption("No crew activity yet. Send a complete request to dispatch the agents.")
        return

    st.caption("Live feed of agent steps, tools, and handoffs (newest first).")
    shown = 0
    for e in reversed(relevant):
        if shown >= limit:
            break
        t = e["type"]
        if t == "decision":
            actor = _agent_name(e.get("actor", "crew"))
            decision = e.get("decision", "")
            reason = e.get("reason", "")
            detail = f"{decision} — {reason[:220]}" if reason else decision
            _agent_card(f"Decision · {actor}", detail)
        elif t == "agent_step":
            agent = _agent_name(e.get("agent", "agent"))
            detail = (e.get("detail") or "")[:400] or "Thinking / acting…"
            _agent_card(f"Working · {agent}", detail)
        elif t == "task_completed":
            agent = _agent_name(e.get("agent", "agent"))
            summary = (e.get("summary") or "")[:350] or "Task finished; results passed up."
            _agent_card(f"Handoff · {agent} → Manager", summary)
        elif t == "tool_call":
            tool = e.get("tool", "tool")
            args = e.get("args") or {}
            preview = (e.get("result_preview") or "")[:220] or "called"
            arg_bits = ", ".join(f"{k}={v}" for k, v in list(args.items())[:3])
            _agent_card(
                f"Tool · {tool}",
                preview,
                f"{arg_bits} · {e.get('latency_s', '?')}s",
            )
        elif t == "rag_retrieval":
            hits = e.get("hits") or []
            src = hits[0].get("section", "") if hits else "no match"
            q = (e.get("query") or "")[:80]
            _agent_card(
                "RAG · knowledge search",
                q,
                f"{len(hits)} hit(s) · {src} · {e.get('latency_s', '?')}s",
            )
        elif t == "prompt_response":
            label = e.get("label", "llm")
            preview = (e.get("response_preview") or "")[:280]
            _agent_card(f"Reply · {label}", preview, f"{e.get('latency_s', '?')}s")
        elif t == "error":
            _agent_card(f"Error · {e.get('where', '')}", e.get("error", ""))
        else:
            continue
        shown += 1


def _render_status(memory: ConversationMemory, obs: ObservabilityLogger):
    """Compact summary of request readiness and crew progress."""
    missing = memory.missing_critical()
    counts = obs.turn_summary()

    if missing:
        st.markdown(
            f'<span class="status-pill">Collecting details</span>',
            unsafe_allow_html=True,
        )
        st.caption("Still needed: " + ", ".join(m.replace("_", " ") for m in missing))
    elif memory.last_recommendation:
        st.markdown(
            f'<span class="status-pill">Recommendation ready</span>',
            unsafe_allow_html=True,
        )
        st.caption("Crew has produced a grounded allocation reply for this request.")
    elif memory.slots:
        st.markdown(
            f'<span class="status-pill">Ready to dispatch</span>',
            unsafe_allow_html=True,
        )
        st.caption("Critical slots filled — next message can run the crew.")
    else:
        st.markdown(
            f'<span class="status-pill">Waiting for input</span>',
            unsafe_allow_html=True,
        )
        st.caption("Describe what you need to begin intake.")

    st.markdown("##### Collected inputs")
    if memory.slots:
        for k, v in memory.slots.items():
            st.markdown(f"- **{k.replace('_', ' ').title()}**: {v}")
    else:
        st.caption("None yet.")

    st.markdown("##### Session")
    st.caption(f"Trace id: `{obs.session_id}`")
    st.caption(f"Turns logged: {len(memory.history)}")

    st.markdown("##### Activity counts")
    if counts:
        labels = {
            "decision": "Decisions",
            "agent_step": "Agent steps",
            "task_completed": "Handoffs",
            "tool_call": "Tool calls",
            "rag_retrieval": "RAG lookups",
            "prompt_response": "LLM replies",
            "error": "Errors",
        }
        for key, label in labels.items():
            if key in counts:
                st.markdown(f"- **{label}**: {counts[key]}")
    else:
        st.caption("No events yet.")

    if memory.last_recommendation:
        with st.expander("Last recommendation preview", expanded=False):
            st.markdown(memory.last_recommendation[:1200])


def _render_controls():
    """Model + conversation switcher (kept compact)."""
    available = list_ollama_models()
    if available:
        default_name = config.OLLAMA_MODEL.split("/", 1)[-1]
        idx = available.index(default_name) if default_name in available else 0
        chosen = st.selectbox("Ollama model", available, index=idx)
        st.session_state.model = f"ollama/{chosen}"
    else:
        st.error("Ollama unreachable — run `ollama serve`.")
        st.session_state.model = config.OLLAMA_MODEL

    st.markdown("##### Conversations")
    if st.button("New conversation", use_container_width=True):
        new_conversation()
        st.rerun()
    for i, c in enumerate(st.session_state.convos):
        active = (i == st.session_state.cur)
        label = (c["title"][:36] or "New conversation")
        if st.button(
            label,
            key=f"convo_{i}",
            type="primary" if active else "secondary",
            use_container_width=True,
        ):
            if not active:
                st.session_state.cur = i
                st.rerun()


# ------------------------------------------------------------------ layout
if "model" not in st.session_state:
    available = list_ollama_models()
    if available:
        default_name = config.OLLAMA_MODEL.split("/", 1)[-1]
        chosen = default_name if default_name in available else available[0]
        st.session_state.model = f"ollama/{chosen}"
    else:
        st.session_state.model = config.OLLAMA_MODEL

render_nav(sidebar=False)
st.title("AI Disaster Relief Resource Allocation Agent")
st.caption(AUTHORS_LINE)
st.markdown(
    f'<p class="credit-line">{ATTRIBUTION_LINE}</p>',
    unsafe_allow_html=True,
)

tab_chat, tab_agents, tab_status, tab_controls = st.tabs(
    ["Chat", "Agents", "Status", "Controls"]
)

with tab_chat:
    for msg in convo["messages"]:
        with st.chat_message(msg["role"],
                             avatar="⛑️" if msg["role"] == "assistant" else "🧑"):
            st.markdown(msg["content"])

with tab_agents:
    st.markdown("##### Crew communication")
    st.caption(
        "Manager · Analysis · Guidance · Matching — steps, tools, and handoffs."
    )
    _render_agent_feed(obs.events)

with tab_status:
    _render_status(memory, obs)

with tab_controls:
    st.markdown("##### Settings & conversations")
    _render_controls()

# Chat input must stay at page scope (Streamlit limitation)
user_input = st.chat_input("Describe the situation or answer the last question...")

if user_input:
    if convo["title"] == "New conversation":
        convo["title"] = user_input[:38]
    convo["messages"].append({"role": "user", "content": user_input})
    with st.chat_message("user", avatar="🧑"):
        st.markdown(user_input)

    with st.chat_message("assistant", avatar="⛑️"):
        model = st.session_state.get("model")
        # Lightweight modules first — page already rendered; keep first reply snappy
        from src import chat
        from src import guardrails

        # -------- guardrail: domain restriction (before spending LLM time)
        if not guardrails.is_in_domain(user_input, memory):
            obs.decision("guardrail", "off-topic message declined",
                         user_input[:100])
            reply = guardrails.OFF_TOPIC_REPLY
            st.markdown(reply)
        elif (canned := chat.smalltalk(user_input, memory)):
            reply = canned
            st.markdown(reply)
        else:
            try:
                # ---- Intake first (direct Ollama) — do NOT load CrewAI/KB yet
                prev_slots = dict(memory.slots)
                with st.spinner("Listening (Ollama intake)..."):
                    extracted, clarify_q = chat.intake(user_input, memory,
                                                       model, obs)
                missing = memory.missing_critical()
                request_changed = dict(memory.slots) != prev_slots

                if missing:
                    obs.decision("intake_agent", "asking for missing details",
                                 ", ".join(missing))
                    reply = clarify_q or chat.fallback_clarify(missing)
                    reply = guardrails.enforce_clarification(reply, missing)
                    st.markdown(reply)
                elif memory.last_recommendation and not request_changed:
                    obs.decision("router", "follow-up → answering from context")
                    with st.spinner("Loading knowledge base..."):
                        from src import tools
                        kb = get_kb()
                        tools.bind(kb, obs)
                    with st.spinner("Replying..."):
                        guide_ctx = kb.retrieve_as_text(user_input,
                                                        source=None)
                        reply = chat.followup_reply(user_input, memory, model,
                                                    obs, guide_ctx)
                    reply, warnings = guardrails.validate_reply(reply)
                    for w in warnings:
                        obs.decision("guardrail", "flagged unverified claim", w)
                    st.markdown(reply)
                else:
                    obs.decision("router",
                                 "request complete → dispatching crew")
                    with st.spinner("Loading CrewAI + knowledge base "
                                    "(first time can take a minute)..."):
                        from src import crew as crew_module
                        from src import tools
                        kb = get_kb()
                        tools.bind(kb, obs)
                    with st.status("Manager coordinating the response crew "
                                   "(Analysis → Guidance → Matching)...",
                                   expanded=True) as status:
                        result = crew_module.run_crew(user_input, memory, obs,
                                                      model=model)
                        status.update(label="Recommendation ready",
                                      state="complete")

                    reply = chat.sanitize(result["reply"])
                    reply, warnings = guardrails.validate_reply(reply)
                    for w in warnings:
                        obs.decision("guardrail", "flagged unverified claim", w)
                    memory.last_recommendation = reply
                    st.markdown(reply)
            except FileNotFoundError as exc:
                obs.error("startup", exc)
                reply = f"⚠️ {exc}"
                st.markdown(reply)
            except Exception as exc:  # noqa: BLE001
                obs.error("turn", exc)
                reply = ("I'm having trouble reaching my reasoning engine "
                         "right now — please try again in a moment.")
                st.markdown(reply)
                with st.expander("Technical details (for the operator)",
                                 expanded=True):
                    st.code(f"{type(exc).__name__}: {exc}")
                    st.caption("Checklist: `ollama serve` running · model "
                               "pulled (Controls tab) · deps installed via "
                               "`./install.sh` (needs litellm) · if "
                               "hierarchical delegation keeps failing, set "
                               "`CREW_PROCESS=sequential` and restart.")

    memory.add_turn("user", user_input)
    memory.add_turn("assistant", reply)
    convo["messages"].append({"role": "assistant", "content": reply})
    st.rerun()
