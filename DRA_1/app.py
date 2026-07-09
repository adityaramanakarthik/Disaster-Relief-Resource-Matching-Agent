"""AI Disaster Relief Resource Allocation Agent — Streamlit chat UI.

Run:  streamlit run app.py
"""
import streamlit as st

import config
from src import chat
from src import crew as crew_module
from src import guardrails, tools
from src.memory import ConversationMemory
from src.observability import ObservabilityLogger
from src.rag import KnowledgeBase

st.set_page_config(page_title="Disaster Relief Agent", page_icon="⛑️",
                   layout="wide")

# Hide Streamlit chrome (Deploy button, toolbar, footer) for a clean demo
st.markdown("""
<style>
[data-testid="stToolbar"], [data-testid="stDecoration"],
.stAppDeployButton, #MainMenu, footer {visibility: hidden; height: 0;}
</style>
""", unsafe_allow_html=True)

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


def _friendly_activity(events: list[dict]):
    """Human-readable agent activity: who did what, who talked to whom."""
    shown = 0
    for e in reversed(events):
        if shown >= 14:
            break
        t = e["type"]
        if t == "decision":
            st.caption(f"🧭 **{e.get('actor', 'crew')}** → {e.get('decision', '')}")
        elif t == "agent_step":
            st.caption(f"🤖 **{e.get('agent') or 'agent'}** working...")
        elif t == "task_completed":
            st.caption(f"✅ **{e.get('agent') or 'agent'}** → handed results "
                       "to Manager")
        elif t == "tool_call":
            st.caption(f"🔧 **{e.get('tool', '')}** ({e.get('latency_s', '?')}s)")
        elif t == "rag_retrieval":
            hits = e.get("hits", [])
            src = hits[0].get("section", "") if hits else "no match"
            st.caption(f"📚 knowledge search: *{e.get('query', '')[:45]}* "
                       f"→ {len(hits)} hit(s) ({src})")
        elif t == "prompt_response":
            st.caption(f"💬 **{e.get('label', '')}** replied "
                       f"({e.get('latency_s', '?')}s)")
        else:
            continue
        shown += 1
    if shown == 0:
        st.caption("No activity yet in this conversation.")


# ------------------------------------------------------------------ sidebar
with st.sidebar:
    st.markdown("## ⛑️ Relief Console")

    available = list_ollama_models()
    if available:
        default_name = config.OLLAMA_MODEL.split("/", 1)[-1]
        idx = available.index(default_name) if default_name in available else 0
        chosen = st.selectbox("Model", available, index=idx)
        st.session_state.model = f"ollama/{chosen}"
    else:
        st.error("Can't reach Ollama — start it with `ollama serve`.")
        st.session_state.model = config.OLLAMA_MODEL

    st.markdown("### 💬 Conversations")
    if st.button("➕ New conversation", use_container_width=True):
        new_conversation()
        st.rerun()
    for i, c in enumerate(st.session_state.convos):
        active = (i == st.session_state.cur)
        if st.button(c["title"][:38] or "New conversation",
                     key=f"convo_{i}",
                     type="primary" if active else "secondary",
                     use_container_width=True):
            if not active:
                st.session_state.cur = i
                st.rerun()

    st.markdown("### 📋 Request status")
    if memory.slots:
        for k, v in memory.slots.items():
            st.markdown(f"- **{k.replace('_', ' ').title()}**: {v}")
    else:
        st.caption("No details collected yet.")
    _missing = memory.missing_critical()
    if _missing:
        st.warning("Still needed: "
                   + ", ".join(m.replace("_", " ") for m in _missing))
    else:
        st.success("All critical details collected.")

    with st.expander("🔍 Agent activity", expanded=False):
        _friendly_activity(obs.events)

# --------------------------------------------------------------------- main
st.title("AI Disaster Relief Resource Allocation Agent")
st.caption("Multi-agent coordination · grounded in the NDMA Survival Guide, "
           "live inventory, field reports and the relief-hub network")

for msg in convo["messages"]:
    with st.chat_message(msg["role"],
                         avatar="⛑️" if msg["role"] == "assistant" else "🧑"):
        st.markdown(msg["content"])

user_input = st.chat_input("Describe the situation or answer the last question...")

if user_input:
    if convo["title"] == "New conversation":
        convo["title"] = user_input[:38]
    convo["messages"].append({"role": "user", "content": user_input})
    with st.chat_message("user", avatar="🧑"):
        st.markdown(user_input)

    with st.chat_message("assistant", avatar="⛑️"):
        model = st.session_state.get("model")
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
                kb = get_kb()
                tools.bind(kb, obs)

                # ---- Intake Agent (extraction + missing-info, one call)
                prev_slots = dict(memory.slots)
                with st.spinner("Listening..."):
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
                    with st.status("Manager coordinating the response crew "
                                   "(Analysis → Guidance → Matching)...",
                                   expanded=False) as status:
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
                with st.expander("🔧 Technical details (for the operator)"):
                    st.code(f"{type(exc).__name__}: {exc}")
                    st.caption("Checklist: `ollama serve` running · model "
                               "pulled (pick one in the sidebar) · if "
                               "hierarchical delegation keeps failing, set "
                               "`CREW_PROCESS=sequential` and restart.")

    memory.add_turn("user", user_input)
    memory.add_turn("assistant", reply)
    convo["messages"].append({"role": "assistant", "content": reply})
    st.rerun()
