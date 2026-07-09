"""AI Disaster Relief Resource Allocation Agent — Streamlit chat UI.

Run:  streamlit run app.py
"""
import html

import streamlit as st

import config
from src.memory import ConversationMemory
from src.observability import ObservabilityLogger

# Heavy deps (crewai, sentence-transformers, chromadb) are imported lazily
# inside the chat turn so the page shell can render immediately.

HUB_HOME = "http://localhost:8080"
HUB_INDIVIDUALS = "http://localhost:8501"
HUB_ORGANIZATIONS = "http://localhost:5050"


def render_nav(*, active: str = "individuals") -> None:
    """Same-tab cross-app nav — matches Organizations site-nav."""

    def _link(key: str, label: str, url: str) -> str:
        cls = "nav-link here" if active == key else "nav-link"
        return (f'<a class="{cls}" href="{html.escape(url, quote=True)}" '
                f'target="_self" rel="noopener">{html.escape(label)}</a>')

    st.markdown(
        f"""
<nav class="site-nav" aria-label="ReliefMatch apps">
  <a class="nav-brand" href="{html.escape(HUB_HOME, quote=True)}" target="_self">RELIEF<span>MATCH</span></a>
  <div class="nav-links">
    {_link("home", "Home", HUB_HOME)}
    {_link("individuals", "Individuals", HUB_INDIVIDUALS)}
    {_link("organizations", "Organizations", HUB_ORGANIZATIONS)}
  </div>
</nav>
""",
        unsafe_allow_html=True,
    )


def render_hero() -> None:
    st.markdown(
        """
<div class="rm-hero">
  <div>
    <h1>🚨 Emergency Resource Matcher</h1>
    <p>A disaster relief resource allocation agent to give you the help you need as soon as you need it and expert advice to navigate your situation.</p>
  </div>
  <div class="rm-badge">⚡ Individuals</div>
</div>
""",
        unsafe_allow_html=True,
    )


st.set_page_config(
    page_title="ReliefMatch",
    layout="wide",
    initial_sidebar_state="collapsed",
)

# Match Organizations shell / panels / dark blue theme
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Bebas+Neue&display=swap');
[data-testid="stToolbar"], [data-testid="stDecoration"],
.stAppDeployButton, #MainMenu, footer {visibility: hidden; height: 0;}
[data-testid="stSidebar"], [data-testid="stSidebarCollapsedControl"] {
  display: none !important;
}

.stApp {
  background:
    radial-gradient(circle at top left, rgba(59,158,255,0.35) 0%, transparent 42%),
    radial-gradient(circle at top right, rgba(29,111,216,0.28) 0%, transparent 40%),
    linear-gradient(165deg, #0a1628 0%, #0c1a2e 45%, #061018 100%);
  color: #e8eef6;
}
.main .block-container {
  max-width: 1400px;
  margin: 24px auto;
  padding: 1.4rem 1.8rem 2rem;
  background: rgba(10, 22, 40, 0.72);
  border: 1px solid rgba(124, 196, 255, 0.22);
  border-radius: 24px;
  backdrop-filter: blur(12px);
  box-shadow: 0 20px 60px rgba(0,0,0,0.35);
}

/* --- shared nav (Organizations parity) --- */
.site-nav {
  display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between;
  gap: 10px; margin-bottom: 14px; padding: 10px 14px;
  background: rgba(10, 22, 40, 0.55); border: 1px solid rgba(124, 196, 255, 0.28);
  border-radius: 14px;
}
.site-nav .nav-brand {
  font-family: "Bebas Neue", Impact, sans-serif;
  color: #f7fafc; font-weight: 700; letter-spacing: 0.08em;
  text-decoration: none; font-size: 1.35rem;
}
.site-nav .nav-brand span { color: #7cc4ff; font-weight: 700; }
.site-nav .nav-links { display: flex; flex-wrap: wrap; gap: 8px; }
.site-nav a.nav-link {
  color: #c5dff5; text-decoration: none; font-size: 0.86rem; font-weight: 700;
  padding: 7px 11px; border-radius: 8px; border: 1px solid transparent;
}
.site-nav a.nav-link:hover {
  color: #7cc4ff; border-color: rgba(124, 196, 255, 0.4);
  background: rgba(59, 158, 255, 0.12);
}
.site-nav a.nav-link.here {
  color: #fff; background: linear-gradient(135deg, #3b9eff, #1d6fd8);
  border-color: transparent; pointer-events: none;
}

.rm-hero {
  display: flex; justify-content: space-between; gap: 16px; align-items: center;
  padding: 20px 24px; margin-bottom: 16px;
  background: linear-gradient(135deg, #1d6fd8 0%, #3b9eff 55%, #7cc4ff 100%);
  color: #fff; border-radius: 22px;
  box-shadow: 0 18px 40px rgba(29,111,216,.35);
}
.rm-hero h1 { margin: 0 0 6px; font-size: 1.55rem; color: #fff !important; }
.rm-hero p { margin: 0; opacity: 0.95; color: #fff !important; font-size: 0.95rem; }
.rm-badge {
  padding: 8px 12px; border-radius: 999px; background: rgba(255,255,255,.22);
  font-weight: 700; color: #fff; white-space: nowrap;
}

h1, h2, h3, h4, h5, h6, p, label, .stMarkdown,
[data-testid="stCaptionContainer"] { color: #e8eef6 !important; }
.credit-line {
  font-size: 0.72rem !important; color: #8fa3b8 !important;
  line-height: 1.4; margin: 0 0 14px 0;
}

[data-testid="stTabs"] [data-baseweb="tab-list"] {
  background: rgba(10, 22, 40, 0.55); border-radius: 10px; padding: 4px; gap: 4px;
}
[data-testid="stTabs"] [data-baseweb="tab"] { color: #8fa3b8 !important; background: transparent !important; }
[data-testid="stTabs"] [aria-selected="true"] {
  color: #f7fafc !important; background: rgba(59, 158, 255, 0.18) !important; border-radius: 8px;
}

[data-testid="stVerticalBlockBorderWrapper"] {
  background: linear-gradient(135deg, rgba(18,35,58,0.96), rgba(10,22,40,0.94)) !important;
  border: 1px solid rgba(59, 158, 255, 0.28) !important;
  border-radius: 20px !important;
}
[data-testid="stChatMessage"] {
  background: transparent !important;
  border: none !important;
  box-shadow: none !important;
  padding: 10px 0 !important;
  max-width: 100% !important;
  gap: 0 !important;
}
[data-testid="stChatMessageAvatarAssistant"],
[data-testid="stChatMessageAvatarUser"],
[data-testid="stChatMessageAvatarCustom"] {
  display: none !important;
}

/* User messages — right-aligned bubble */
[data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarUser"]) {
  flex-direction: column !important;
  align-items: flex-end !important;
  margin-left: 22% !important;
}
.rm-user-bubble {
  display: inline-block;
  background: rgba(29, 111, 216, 0.22);
  border: 1px solid rgba(59, 158, 255, 0.38);
  border-radius: 18px;
  padding: 10px 14px;
  color: #f7fafc;
  font-size: 0.95rem;
  line-height: 1.5;
  max-width: 100%;
  text-align: left;
}
.rm-user-bubble p { margin: 0; }

/* Assistant replies — plain text, no bubble */
[data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarAssistant"]):not(:has(.rm-processing))
  [data-testid="stChatMessageContent"] [data-testid="stMarkdownContainer"] > div {
  background: transparent !important;
  border: none !important;
  box-shadow: none !important;
  padding: 2px 0 !important;
  color: #e8eef6 !important;
  font-size: 0.95rem;
  line-height: 1.65;
  max-width: 100%;
}

/* Processing — muted dashed bubble while thinking */
[data-testid="stChatMessage"]:has(.rm-processing) [data-testid="stChatMessageContent"] {
  background: rgba(10, 22, 40, 0.72) !important;
  border: 1px dashed rgba(59, 158, 255, 0.32) !important;
  border-radius: 12px !important;
  padding: 12px 14px !important;
  max-width: 94% !important;
}
[data-testid="stChatMessage"]:has(.rm-processing) .rm-processing {
  display: none !important;
}
[data-testid="stChatMessage"]:has(.rm-processing) [data-testid="stStatusWidget"] {
  background: transparent !important;
  border: none !important;
}
[data-testid="stChatMessage"]:has(.rm-processing) [data-testid="stStatusWidget"] label,
[data-testid="stChatMessage"]:has(.rm-processing) [data-testid="stStatusWidget"] p,
[data-testid="stChatMessage"]:has(.rm-processing) [data-testid="stStatusWidget"] span {
  color: #8fa3b8 !important;
  font-size: 0.88rem !important;
}
[data-testid="stChatMessage"]:has(.rm-processing) [data-testid="stExpander"] details {
  background: rgba(7, 17, 31, 0.55) !important;
  border-color: rgba(59, 158, 255, 0.22) !important;
}

[data-testid="stBottomBlockContainer"] {
  background: rgba(10, 22, 40, 0.95) !important;
  border-top: 1px solid rgba(59, 158, 255, 0.28) !important;
}
[data-testid="stChatInput"] > div {
  background: rgba(7, 17, 31, 0.92) !important;
  border: 1px solid rgba(59, 158, 255, 0.35) !important;
  border-radius: 14px !important;
}
[data-testid="stChatInput"] textarea {
  background: transparent !important; color: #e8eef6 !important;
}
[data-testid="stButton"] button {
  border-radius: 8px !important;
}
[data-testid="stButton"] button[kind="secondary"] {
  background: rgba(18, 35, 58, 0.85) !important;
  color: #e8eef6 !important;
  border: 1px solid rgba(59, 158, 255, 0.28) !important;
}
[data-testid="stButton"] button[kind="primary"] {
  background: linear-gradient(135deg, #3b9eff, #1d6fd8) !important;
  border: none !important; color: #fff !important;
}
[data-testid="stSelectbox"] div[data-baseweb="select"] > div {
  background: rgba(7, 17, 31, 0.85) !important;
  color: #e8eef6 !important;
  border-color: rgba(59, 158, 255, 0.35) !important;
}
[data-testid="stExpander"] details {
  background: rgba(10, 22, 40, 0.55) !important;
  border-color: rgba(59, 158, 255, 0.25) !important;
  color: #e8eef6 !important;
}

.agent-card {
  background: rgba(18, 35, 58, 0.85); border: 1px solid rgba(59, 158, 255, 0.28);
  border-radius: 10px; padding: 10px 12px; margin-bottom: 8px;
  font-size: 0.88rem; line-height: 1.4; color: #e8eef6;
}
.agent-card .who {
  color: #7cc4ff; font-weight: 700; font-size: 0.78rem;
  letter-spacing: 0.04em; text-transform: uppercase; margin-bottom: 4px;
}
.agent-card .what { color: #e8eef6; }
.agent-card .meta { color: #8fa3b8; font-size: 0.75rem; margin-top: 4px; }
.status-pill {
  display: inline-block; padding: 3px 9px; border-radius: 999px;
  font-size: 0.75rem; font-weight: 700;
  background: rgba(59, 158, 255, 0.22); color: #7cc4ff;
}
[data-testid="stVerticalBlockBorderWrapper"]:has(.chat-rail) [data-testid="stButton"] button {
  text-align: left; justify-content: flex-start; font-size: 0.82rem;
}
</style>
""", unsafe_allow_html=True)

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
def _convo_label(c: dict, index: int) -> str:
    title = (c.get("title") or "New conversation").strip()
    if title != "New conversation":
        return title if len(title) <= 48 else title[:45] + "…"
    return "New conversation"


def new_conversation():
    # Don't stack empty drafts — reuse the current one if it's still blank.
    if st.session_state.convos:
        cur = st.session_state.convos[st.session_state.cur]
        mem = cur.get("memory")
        if (cur.get("title") == "New conversation"
                and len(cur.get("messages", [])) <= 1
                and mem is not None
                and not mem.slots
                and not mem.last_recommendation):
            return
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
if "cur" not in st.session_state or not (
        0 <= st.session_state.cur < len(st.session_state.convos)):
    st.session_state.cur = max(0, len(st.session_state.convos) - 1)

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


def _status_line_for_event(e: dict) -> str | None:
    """One-line summary for the in-chat progress box."""
    t = e.get("type")
    if t == "decision":
        actor = _agent_name(e.get("actor", ""))
        decision = e.get("decision", "")
        if actor == "recommend" or decision.startswith("Checking") or decision.startswith("Matching"):
            return decision
        return f"**{actor}** — {decision}"
    if t == "tool_call":
        tool = e.get("tool", "tool")
        args = e.get("args") or {}
        arg_bits = ", ".join(f"{k}={v!r}" for k, v in list(args.items())[:2])
        lat = e.get("latency_s", "?")
        return f"🔧 `{tool}`({arg_bits}) — {lat}s"
    if t == "task_completed":
        agent = _agent_name(e.get("agent", "agent"))
        return f"✓ **{agent}** finished — passing to Manager"
    if t == "agent_step":
        agent = _agent_name(e.get("agent", "agent"))
        detail = (e.get("detail") or "")[:120]
        return f"↳ **{agent}** {detail}" if detail else None
    if t == "prompt_response" and e.get("label") == "recommend":
        lat = e.get("latency_s", "?")
        return f"✓ Recommendation drafted — {lat}s"
    if t == "error":
        return f"⚠️ {e.get('where', 'error')}: {e.get('error', '')[:100]}"
    return None


def _run_with_live_status(status, obs, *, mode: str, run_fn):
    """Stream observability events into st.status while work runs."""
    seen_lines: set[str] = set()

    def emit(line: str | None) -> None:
        if line and line not in seen_lines:
            status.write(line)
            seen_lines.add(line)

    if mode == "crew":
        emit("**Plan:** Analysis → Guidance → Matching → Manager")
    else:
        emit("**Plan:** Needs check → Inventory → Guide → Reply")
    emit("_Starting…_")

    def on_progress(events, elapsed_s):
        status.update(
            label=f"Working… ({int(elapsed_s)}s elapsed)",
            state="running",
        )
        for e in events:
            emit(_status_line_for_event(e))

    return run_fn(on_progress=on_progress, on_step=lambda m: emit(m))


def _process_turn(user_input: str, memory, obs, convo) -> str:
    model = st.session_state.get("model")
    from src import chat
    from src import guardrails

    _maybe_title_conversation(convo, user_input, memory, model, obs)

    if not guardrails.is_in_domain(user_input, memory):
        obs.decision("guardrail", "off-topic message declined", user_input[:100])
        return guardrails.OFF_TOPIC_REPLY
    if canned := chat.smalltalk(user_input, memory):
        return canned

    try:
        prev_slots = dict(memory.slots)
        with st.spinner("Listening (Ollama intake)..."):
            _, clarify_q = chat.intake(user_input, memory, model, obs)
        missing = memory.missing_critical()
        request_changed = dict(memory.slots) != prev_slots

        if missing:
            obs.decision("intake_agent", "asking for missing details",
                         ", ".join(missing))
            reply = clarify_q or chat.fallback_clarify(missing)
            reply = guardrails.enforce_clarification(reply, missing)
            return reply
        if memory.last_recommendation and not request_changed:
            obs.decision("router", "follow-up → answering from context")
            with st.spinner("Loading knowledge base..."):
                from src import tools
                kb = get_kb()
                tools.bind(kb, obs)
            with st.spinner("Replying..."):
                guide_ctx = kb.retrieve_as_text(user_input, source=None)
                reply = chat.followup_reply(user_input, memory, model, obs,
                                            guide_ctx)
            reply, warnings = guardrails.validate_reply(reply)
            for w in warnings:
                obs.decision("guardrail", "flagged unverified claim", w)
            return reply

        obs.decision("router", "request complete → dispatching crew")
        with st.spinner("Loading knowledge base (first time can take a minute)..."):
            from src import tools
            kb = get_kb()
            tools.bind(kb, obs)

        mode = config.RECOMMEND_MODE
        label = (
            "Building your recommendation "
            f"({'fast' if mode != 'crew' else 'full crew'}, "
            f"up to {config.CREW_TIMEOUT_S}s)…"
        )
        with st.status(label, expanded=True) as status:
            if mode == "crew":
                from src import crew as crew_module

                def _run_crew(**kw):
                    return crew_module.run_crew(
                        user_input, memory, obs, model=model,
                        on_progress=kw["on_progress"],
                    )

                result = _run_with_live_status(
                    status, obs, mode="crew", run_fn=_run_crew)
            else:
                from src import recommend

                def _run_fast(**kw):
                    return recommend.run_fast(
                        user_input, memory, obs, kb, model=model,
                        on_step=kw.get("on_step"),
                    )

                result = _run_with_live_status(
                    status, obs, mode="fast", run_fn=_run_fast)

            status.update(
                label=f"Recommendation ready ({result['latency_s']}s)",
                state="complete",
            )

        reply = chat.sanitize(result["reply"])
        reply, warnings = guardrails.validate_reply(reply)
        for w in warnings:
            obs.decision("guardrail", "flagged unverified claim", w)
        memory.last_recommendation = reply
        return reply
    except chat.IntakeError as exc:
        obs.error("intake_agent", exc)
        return f"⚠️ {exc}"
    except FileNotFoundError as exc:
        obs.error("startup", exc)
        return f"⚠️ {exc}"
    except Exception as exc:  # noqa: BLE001
        obs.error("turn", exc)
        if exc.__class__.__name__ == "CrewTimeoutError":
            return f"⚠️ {exc}"
        with st.expander("Technical details (for the operator)", expanded=True):
            st.code(f"{type(exc).__name__}: {exc}")
            st.caption("Checklist: `ollama serve` running · model pulled "
                       "(Controls tab) · deps via `./install.sh`")
        return ("I'm having trouble reaching my reasoning engine right now — "
                "please try again in a moment.")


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


def _maybe_title_conversation(convo: dict, user_message: str, memory,
                                model, obs) -> None:
    if convo.get("title") != "New conversation":
        return
    from src import chat
    convo["title"] = chat.suggest_conversation_title(
        user_message, memory, model, obs)


def _render_chat_bubble(role: str, content: str) -> None:
    """Cursor-style: user in bubble, assistant plain text."""
    with st.chat_message(role, avatar=None):
        if role == "user":
            body = _esc(content).replace("\n", "<br>")
            st.markdown(
                f'<div class="rm-user-bubble"><p>{body}</p></div>',
                unsafe_allow_html=True,
            )
        else:
            st.markdown(content)


def _render_chat_sidebar():
    """Left rail: new chat + conversation list (ChatGPT-style)."""
    if st.button("+ New conversation", use_container_width=True, key="new_convo_btn"):
        new_conversation()
        st.session_state.pop("_processing_turn", None)
        st.rerun()

    st.caption("Recent")
    for i in reversed(range(len(st.session_state.convos))):
        c = st.session_state.convos[i]
        label = _convo_label(c, i)
        active = i == st.session_state.cur
        if st.button(
            label,
            key=f"sidebar_convo_{i}",
            type="primary" if active else "secondary",
            use_container_width=True,
        ):
            if not active:
                st.session_state.cur = i
                st.session_state.pop("_processing_turn", None)
                st.rerun()


def _render_chat_memory(memory: ConversationMemory):
    """Compact collected slots under the sidebar list."""
    with st.expander("Request details", expanded=False):
        if memory.slots:
            for k, v in memory.slots.items():
                st.markdown(f"**{k.replace('_', ' ').title()}:** {v}")
        else:
            st.caption("Nothing collected yet.")
        if memory.last_recommendation:
            st.caption("Recommendation delivered in this chat.")


def _render_settings():
    """Operator settings only — no conversation history here."""
    available = list_ollama_models()
    if available:
        default_name = config.OLLAMA_MODEL.split("/", 1)[-1]
        idx = available.index(default_name) if default_name in available else 0
        chosen = st.selectbox("Ollama model", available, index=idx)
        st.session_state.model = f"ollama/{chosen}"
    else:
        st.error("Ollama unreachable — run `ollama serve`.")
        st.session_state.model = config.OLLAMA_MODEL

    mode = config.RECOMMEND_MODE
    st.caption(
        f"Recommendation engine: **{mode}** "
        f"({'tools + 1 Ollama call' if mode != 'crew' else 'full CrewAI crew'}). "
        "Set `RECOMMEND_MODE=crew` in the environment to switch."
    )


# ------------------------------------------------------------------ layout
if "model" not in st.session_state:
    available = list_ollama_models()
    if available:
        default_name = config.OLLAMA_MODEL.split("/", 1)[-1]
        chosen = default_name if default_name in available else available[0]
        st.session_state.model = f"ollama/{chosen}"
    else:
        st.session_state.model = config.OLLAMA_MODEL

render_nav(active="individuals")
render_hero()
st.markdown(
    f'<p class="credit-line">{ATTRIBUTION_LINE}</p>',
    unsafe_allow_html=True,
)

tab_chat, tab_agents, tab_status, tab_controls = st.tabs(
    ["Chat", "Agents", "Status", "Controls"]
)

user_input = None

with tab_chat:
    rail_col, main_col = st.columns([1, 2.6], gap="small")

    with rail_col:
        with st.container(border=True):
            st.markdown('<div class="chat-rail"></div>', unsafe_allow_html=True)
            _render_chat_sidebar()
            _render_chat_memory(memory)

    with main_col:
        topic = _convo_label(convo, st.session_state.cur)
        if topic != "New conversation":
            st.markdown(f"#### {topic}")

        for msg in convo["messages"]:
            _render_chat_bubble(msg["role"], msg["content"])

        pending = st.session_state.get("_processing_turn")
        if pending:
            with st.chat_message("assistant", avatar=None):
                st.markdown(
                    '<span class="rm-processing" aria-hidden="true"></span>',
                    unsafe_allow_html=True,
                )
                reply = _process_turn(pending, memory, obs, convo)
            memory.add_turn("user", pending)
            memory.add_turn("assistant", reply)
            convo["messages"].append({"role": "assistant", "content": reply})
            st.session_state.pop("_processing_turn", None)
            st.rerun()

        user_input = st.chat_input(
            "Describe the situation or answer the last question...")

with tab_agents:
    st.markdown("##### Crew communication")
    st.caption(
        "Manager · Analysis · Guidance · Matching — steps, tools, and handoffs."
    )
    _render_agent_feed(obs.events)

with tab_status:
    _render_status(memory, obs)

with tab_controls:
    st.markdown("##### Settings")
    _render_settings()

if user_input:
    convo["messages"].append({"role": "user", "content": user_input})
    st.session_state["_processing_turn"] = user_input
    st.rerun()
