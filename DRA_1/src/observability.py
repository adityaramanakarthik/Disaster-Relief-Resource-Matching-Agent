"""Observability: execution traces, decision logs, tool/RAG logs, latency, errors.

Every event is appended to logs/trace_<session>.jsonl and kept in memory so the
Streamlit sidebar can render a live activity feed.
"""
import json
import time
import traceback
import uuid
from datetime import datetime, timezone

import config


class ObservabilityLogger:
    def __init__(self, session_id: str | None = None):
        self.session_id = session_id or uuid.uuid4().hex[:8]
        self.events: list[dict] = []
        self.log_path = config.LOG_DIR / f"trace_{self.session_id}.jsonl"

    # ------------------------------------------------------------------ core
    def log(self, event_type: str, **payload) -> dict:
        event = {
            "ts": datetime.now(timezone.utc).isoformat(),
            "session": self.session_id,
            "type": event_type,
            **payload,
        }
        self.events.append(event)
        try:
            with open(self.log_path, "a", encoding="utf-8") as f:
                f.write(json.dumps(event, ensure_ascii=False, default=str) + "\n")
        except OSError:
            pass  # never let logging break the app
        return event

    # ------------------------------------------------------- typed shortcuts
    def agent_step(self, agent: str, detail: str):
        self.log("agent_step", agent=agent, detail=detail[:2000])

    def decision(self, actor: str, decision: str, reason: str = ""):
        self.log("decision", actor=actor, decision=decision, reason=reason[:1000])

    def tool_call(self, tool: str, args: dict, result_preview: str, latency_s: float):
        self.log("tool_call", tool=tool, args=args,
                 result_preview=str(result_preview)[:800],
                 latency_s=round(latency_s, 3))

    def rag_retrieval(self, query: str, hits: list[dict], latency_s: float):
        self.log("rag_retrieval", query=query,
                 hits=[{"section": h.get("section"), "page": h.get("page"),
                        "score": h.get("score")} for h in hits],
                 latency_s=round(latency_s, 3))

    def prompt_response(self, label: str, prompt_preview: str, response_preview: str,
                        latency_s: float):
        self.log("prompt_response", label=label,
                 prompt_preview=str(prompt_preview)[:600],
                 response_preview=str(response_preview)[:600],
                 latency_s=round(latency_s, 3))

    def error(self, where: str, exc: Exception):
        self.log("error", where=where, error=str(exc),
                 trace=traceback.format_exc()[-2000:])

    # ------------------------------------------------------------- utilities
    def timer(self):
        return time.perf_counter()

    def turn_summary(self) -> dict:
        counts: dict[str, int] = {}
        for e in self.events:
            counts[e["type"]] = counts.get(e["type"], 0) + 1
        return counts
