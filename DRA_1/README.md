# AI Disaster Relief Resource Allocation Agent

**Authors:** Aditya Ramana Karthik (155), Divyansh Kaushik (173), Ghanshyam Saraswat (109)

Property of the authors above, in partial fulfillment of the requirements of HIMSHIKHAR 2026 at IIT Mandi with MASAI SCHOOL.

A conversational AI chatbot for disaster-relief resource allocation. It gathers
missing information through natural dialogue, reasons with a **CrewAI
hierarchical multi-agent system** on a **local Ollama LLM**, retrieves guidance
from the **Disaster Survival Guide via RAG** (semantic chunking + semantic
search), and recommends resources grounded in synthetic inventory
(`resources.json`) and demand (`needs.json`) databases.

Every conversation is fully independent — memory lives only inside the current
session and nothing is persisted across conversations.

## Architecture

The system is **chat-first**: a fast conversational layer runs on every turn,
and the heavy crew is dispatched only once the request is complete.

```
User ──► Streamlit chat UI (app.py — multi-conversation sidebar)
              │  input guardrail (domain check)
              ▼
   CONVERSATIONAL LAYER (src/chat.py — direct Ollama calls, every turn)
        ├─ INTAKE AGENT (Extraction + Missing-Info merged, ONE call)
        │     → entities into session memory; asks natural follow-up
        │       questions when location/resource/quantity/urgency missing
        └─ Follow-up responder → answers from conversation context after a
              recommendation (request unchanged → no crew re-dispatch)
              │ (only when the request is COMPLETE or CHANGED)
              ▼
   DISPATCH: Relief Coordination MANAGER (CrewAI hierarchical process)
        ├─ Analysis Agent    → severity, feasibility, conflicts, history,
        │     field reports, hubs, rumor check
        │     tools: query_needs_database, list_all_resources,
        │            search_field_reports, find_relief_hubs,
        │            check_rumor_registry
        ├─ RAG Retrieval Agent → guide + crisis-response guidance, citations
        │     tools: search_survival_guide, search_crisis_responses
        └─ Resource Matching Agent → availability, shortages, alternatives
              tools: check_resource_availability, list_all_resources,
                     query_needs_database
              │
              ▼  output guardrails (sanitize reasoning leaks, inventory
                 validation, dietary check, forced clarification)
        Final reply + sidebar (conversations, request status, agent activity)
```

**Vector database** — ChromaDB (persistent, local, at `.cache/chroma`), cosine
space, sentence-transformer embeddings. One collection with source-tagged
documents; the index rebuilds automatically when any source file changes.

| source          | file                              | content                              |
|-----------------|-----------------------------------|--------------------------------------|
| `guide`         | data/survival_guide.md            | curated NDMA survival guide          |
| `crisis_qa`     | data/crisis_qa.md                 | vetted crisis-response Q&A           |
| `rumor_watch`   | data/rumor_watch.md               | known fake-news patterns (all FALSE) |
| `field_reports` | data/disaster_tweets_sample.csv   | disaster tweets (target==1 only)     |
| `hubs`          | data/hubs.csv                     | pan-India relief hub network         |

Structured lookups stay OUT of the vector store on purpose: exact quantities
come from `resources.json` / `needs.json` / `hubs.csv` via tools, so stock
numbers are never paraphrased by retrieval.

**RAG details** — the PDF is chunked *semantically* (breakpoint method): each
page is split into sentences, consecutive sentences are embedded
(`all-MiniLM-L6-v2`) and the text is split where cosine similarity between
neighbours drops below a percentile threshold, i.e. where the topic shifts —
not at fixed sizes. Retrieval is cosine similarity over normalized embeddings
with a minimum-relevance guardrail and (section, page) citations. The index is
cached under `.cache/`.

## Guardrails (and how to verify each one)

| # | Guardrail | Where | How to verify |
|---|-----------|-------|---------------|
| 1 | Domain gate — off-topic input declined before any LLM call | `guardrails.is_in_domain` | Ask "best pizza recipe?" in a fresh conversation → canned redirect; trace logs `off-topic message declined` |
| 2 | No-guessing — critical slots missing ⇒ must ask, never assume | intake router + `enforce_clarification` | Say "we need help" → bot asks, never allocates |
| 3 | Tool-grounded inventory — stock claims only from tool output | agent prompts + tools returning "NO INVENTORY MATCH" | Ask for insulin → declared unavailable + real alternative |
| 4 | Deterministic arithmetic — all unit math done in Python | `assess_resource_coverage` tool | Ask for 5000 meals (not divisible by 3) → exact "1667 kits (rounded up)" verdict; `test_smoke.py` asserts it |
| 5 | Retrieval validation — weak matches (< 0.30 similarity) dropped; empty retrieval returns "do not invent" | `rag.retrieve` | Sidebar agent activity shows hit counts + scores |
| 6 | Reasoning-leak sanitizer — "Thought:/Final Answer:" stripped | `chat.sanitize` | `test_smoke.py` asserts it |
| 7 | Output validation — unverified resource mentions flagged | `guardrails.validate_reply` | Trace logs `flagged unverified claim` |
| 8 | Dietary hard-check — non-veg claims auto-corrected (inventory is veg-only) | `guardrails.validate_reply` | `test_smoke.py` asserts the correction fires |
| 9 | Misinformation check — dramatic claims matched against rumor registry | `check_rumor_registry` tool | Relay the "magnitude 9 predicted tomorrow" rumor → flagged FALSE with correction |

Every guardrail firing is logged as an event in `logs/trace_<session>.jsonl`
(type `decision`, actor `guardrail`/`router`) and surfaces in the sidebar's
"Agent activity" expander — that's the audit trail for the demo.

**Observability** — every agent step, delegation decision, tool call, RAG
retrieval, prompt/response pair, latency and error is appended to
`logs/trace_<session>.jsonl` and mirrored live in the sidebar.

## Setup

1. **Ollama** (already installed) — pull the model and make sure the server runs:
   ```
   ollama pull llama3.1:8b
   ollama serve
   ```
2. **Python deps** (Python 3.10+):
   ```
   pip install -r requirements.txt
   ```
3. **Survival guide** — copy `Disaster survival guide.pdf` into the `data/`
   folder (exact filename, or change `SURVIVAL_GUIDE_PATH` in `config.py`).

## Run

```
streamlit run app.py
```

First message to try: `We need medical supplies urgently.` The bot should ask
where, how much, and how urgent — then recommend stock from inventory with
survival-guide tips and citations.

## Configuration (env vars)

| Variable        | Default                  | Purpose                          |
|-----------------|--------------------------|----------------------------------|
| `OLLAMA_MODEL`  | `ollama/llama3.1:8b`     | Any Ollama model                 |
| `OLLAMA_BASE_URL` | `http://localhost:11434` | Ollama endpoint                |
| `CREW_PROCESS`  | `hierarchical`           | `sequential` fallback if the local model struggles with hierarchical delegation |

## Project layout

```
app.py                  Streamlit chat UI + orchestration per turn
config.py               All tunables (model, thresholds, paths)
data/resources.json     Synthetic inventory (heterogeneous schemas per type)
data/needs.json         Synthetic active + historical requests
src/crew.py             Manager + 5 subordinate agents, tasks, hierarchical crew
src/rag.py              PDF extraction, semantic chunking, embeddings, retrieval
src/tools.py            CrewAI tools over the JSON datasets and RAG index
src/memory.py           In-session slot memory (never persisted)
src/guardrails.py       Domain gate, inventory validation, clarification enforcement
src/observability.py    JSONL trace logging (agents, tools, RAG, latency, errors)
logs/                   Per-session traces
.cache/                 Cached chunk embeddings
```

## Troubleshooting

- **Hierarchical mode loops or errors** — small local models sometimes mangle
  CrewAI's delegation format. Set `CREW_PROCESS=sequential` and restart; the
  same agents then run as a managed pipeline with the manager writing the
  final reply.
- **Slow first turn** — the embedding model downloads once and the PDF index
  builds once; later turns are much faster.
- **`Survival guide not found`** — the PDF isn't in `data/` yet (step 3).
