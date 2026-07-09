"""Conversational front layer — chats first, dispatches the crew later.

The INTAKE AGENT (Information Extraction + Missing Information merged into a
single LLM call) runs here on every turn, so the bot can hold a natural
conversation. The heavy CrewAI crew (Analysis + RAG + Matching under the
Manager) is dispatched only once the request is complete.

Also owns `sanitize()`, which strips leaked agent reasoning ("Thought:",
"Final Answer:", JSON wrappers) so internal monologue never reaches the user.
"""
import json
import re
import time
import urllib.request

import config

# ------------------------------------------------------------------ ollama
def _ollama_chat(messages: list[dict], model: str | None = None,
                 temperature: float = 0.2, timeout: int = 180) -> str:
    name = (model or config.OLLAMA_MODEL).split("/", 1)[-1]
    payload = {
        "model": name,
        "messages": messages,
        "stream": False,
        "options": {"temperature": temperature},
    }
    req = urllib.request.Request(
        f"{config.OLLAMA_BASE_URL}/api/chat",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())["message"]["content"]


# ---------------------------------------------------------------- sanitize
_NOISE_LINE = re.compile(
    r"^\s*(Thought|Action|Action Input|Observation|Reasoning|Plan|Step \d+)\s*[:\-].*$",
    re.IGNORECASE | re.MULTILINE,
)
_NOISE_PHRASES = [
    "I now can give a great answer", "I now know the final answer",
    "my best complete final answer", "Here is the final answer",
]


def sanitize(text: str) -> str:
    """Remove leaked agent reasoning / JSON scaffolding from a reply."""
    if not text:
        return text
    # keep only what follows the last 'Final Answer:'
    if "Final Answer:" in text:
        text = text.rsplit("Final Answer:", 1)[1]
    # unwrap {"reply": "..."} style JSON if the model returned it anyway
    m = re.search(r"\{.*\}", text, re.DOTALL)
    if m:
        try:
            data = json.loads(m.group(0))
            if isinstance(data, dict) and data.get("reply"):
                text = str(data["reply"])
        except json.JSONDecodeError:
            pass
    text = re.sub(r"```(?:json|text)?", "", text)
    text = _NOISE_LINE.sub("", text)
    for p in _NOISE_PHRASES:
        text = re.sub(re.escape(p) + r"[.:]?", "", text, flags=re.IGNORECASE)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip().strip('"').strip()


# ----------------------------------------------------------- small talk
_GREETING = re.compile(
    r"^(hi|hello|hey|namaste|good (morning|afternoon|evening)|yo)[!. ]*$",
    re.IGNORECASE)
_THANKS = re.compile(
    r"^(ok(ay)?[,. ]*)?(thanks|thank you|thankyou|great|perfect|got it|nice)"
    r"[!. ]*$", re.IGNORECASE)


def smalltalk(message: str, memory) -> str | None:
    msg = message.strip()
    if len(msg.split()) <= 4:
        if _GREETING.match(msg):
            return ("Hello! Tell me about the situation — what's happening, "
                    "where, and what do you need?")
        if _THANKS.match(msg):
            return ("You're welcome — stay safe. If anything changes or you "
                    "need more resources, just tell me.")
    return None


# --------------------------------------- Intake Agent (extraction + gaps)
# The Information Extraction and Missing Information agents are MERGED into
# one intake call: extract entities AND draft the clarification question in a
# single LLM round-trip.
_INTAKE_SYSTEM = """You are the intake coordinator of a disaster-relief \
assistant. In ONE response you must do two jobs:
1. EXTRACT fields the user has stated (in this message or earlier in the
   conversation). Never guess; use null for anything not stated.
   - resource_type: what they need (e.g. medicine, water, boats, medical team)
   - quantity: amount with unit if given (e.g. "5 vials", "2000 litres")
   - urgency: only if stated or implied by words like urgent/ASAP/emergency
2. If any CRITICAL field (location, resource_type, quantity, urgency) is still
   unknown, write ONE short warm chat message for the user: acknowledge what
   you understood, then ask for ONLY the missing pieces (bundle into at most 2
   questions; never re-ask known facts). If someone is in immediate
   life-threatening danger, tell them to call 112 first. If nothing critical
   is missing, set "clarify" to null.
   EVACUATION RULE: when the user asks for transport/vehicles/evacuation for
   people, and it is not yet known whether anyone is injured or unable to sit,
   include that question — it decides between ordinary vehicles and an
   ambulance (stretcher). Record the answer in "constraints".

Respond with ONLY this JSON object, no other text:
{"extracted": {"location":..., "resource_type":..., "quantity":...,
 "urgency":..., "beneficiary":..., "constraints":..., "notes":...},
 "clarify": "<chat message asking for missing details>" or null}"""


def _parse_intake(raw: str) -> tuple[dict, str | None]:
    m = re.search(r"\{.*\}", raw, re.DOTALL)
    if not m:
        return {}, None
    try:
        data = json.loads(m.group(0))
    except json.JSONDecodeError:
        return {}, None
    if not isinstance(data, dict):
        return {}, None
    extracted = data.get("extracted")
    if not isinstance(extracted, dict):
        # model may have returned the flat entity object itself
        extracted = {k: v for k, v in data.items() if k != "clarify"}
    clarify = data.get("clarify")
    clarify = sanitize(str(clarify)) if clarify else None
    return extracted, clarify


def intake(user_message: str, memory, model, obs) -> tuple[dict, str | None]:
    """One call: update memory slots AND get a clarify question if needed."""
    t0 = time.perf_counter()
    notes = f"[Coordinator notes — facts already known: {json.dumps(memory.slots)}]"
    messages = ([{"role": "system", "content": _INTAKE_SYSTEM}]
                + _history_messages(memory)
                + [{"role": "user", "content": f"{user_message}\n\n{notes}"}])
    try:
        raw = _ollama_chat(messages, model=model, temperature=0.1)
    except Exception as exc:  # noqa: BLE001
        obs.error("intake_agent", exc)
        return {}, None
    obs.prompt_response("intake_agent", user_message, raw,
                        time.perf_counter() - t0)
    extracted, clarify = _parse_intake(raw)
    memory.update_slots(extracted)
    obs.decision("intake_agent", "slots_updated", json.dumps(memory.slots))
    return extracted, clarify


def fallback_clarify(missing: list[str]) -> str:
    labels = {"location": "the affected location",
              "resource_type": "what resources you need",
              "quantity": "how much or how many",
              "urgency": "how urgent this is"}
    return ("Thanks — to move on this I still need "
            + ", and ".join(labels.get(m, m) for m in missing) + ". "
            "Could you share that?")


def _history_messages(memory, limit: int = 10) -> list[dict]:
    """Previous turns as REAL chat messages so the model natively follows
    the conversation instead of reading a flattened transcript."""
    return [{"role": t["role"], "content": t["content"]}
            for t in memory.history[-limit:]]


# ---------------------------------------------------- follow-up responder
_FOLLOWUP_SYSTEM = """You are a calm disaster-relief coordinator continuing an \
ongoing chat. You have already made a resource recommendation in this \
conversation. Answer the user's latest message directly, using the \
conversation history and the coordinator notes.
Rules:
- No reasoning out loud; never mention agents, tools or JSON.
- NEVER invent inventory, quantities or dietary options. Only repeat stock
  figures already stated earlier in this conversation.
- All food stock is vegetarian (RTE kits = 3 vegetarian meals each).
- If SURVIVAL GUIDE EXTRACTS are provided and relevant, use them and cite the
  (section) they came from. If they aren't relevant, ignore them.
- If the user asks something you cannot answer from the conversation or the
  extracts, say so plainly.
- 2-6 sentences, warm and professional."""


def followup_reply(user_message: str, memory, model, obs,
                   guide_context: str | None = None) -> str:
    """Contextual answer for turns AFTER a recommendation, when the request
    itself has not changed (questions, thanks, guidance requests...)."""
    t0 = time.perf_counter()
    notes = f"[Coordinator notes — known facts:\n{memory.known_facts_text()}"
    if guide_context:
        notes += f"\n\nSURVIVAL GUIDE EXTRACTS:\n{guide_context}"
    notes += "]"
    messages = ([{"role": "system", "content": _FOLLOWUP_SYSTEM}]
                + _history_messages(memory)
                + [{"role": "user", "content": f"{user_message}\n\n{notes}"}])
    try:
        raw = _ollama_chat(messages, model=model, temperature=0.3)
    except Exception as exc:  # noqa: BLE001
        obs.error("followup_chat", exc)
        raw = ("I may have lost the thread for a moment — could you rephrase "
               "that?")
    obs.prompt_response("followup_chat", user_message, raw,
                        time.perf_counter() - t0)
    return sanitize(raw)
