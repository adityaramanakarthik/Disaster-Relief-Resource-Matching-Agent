"""Lightweight conversational memory — current conversation ONLY.

Stores slots collected so far (location, resource type, quantity, urgency,
follow-up answers...). Nothing is persisted across conversations: a new
ConversationMemory is created per session and never written to disk.
"""
import config

SLOT_NAMES = [
    "location", "resource_type", "quantity", "urgency",
    "beneficiary", "delivery_timeframe", "constraints", "contact", "notes",
]

_EMPTY = {None, "", "null", "none", "unknown", "not specified", "n/a", "na", "unclear"}


class ConversationMemory:
    def __init__(self):
        self.slots: dict[str, str] = {}
        self.history: list[dict] = []          # [{"role","content"}]
        self.last_recommendation: str | None = None

    # ----------------------------------------------------------------- slots
    def update_slots(self, extracted: dict):
        """Merge newly extracted entities; never overwrite with empty values."""
        for key, value in (extracted or {}).items():
            k = key.strip().lower().replace(" ", "_")
            if k not in SLOT_NAMES:
                continue
            v = str(value).strip() if value is not None else ""
            if v.lower() in _EMPTY:
                continue
            self.slots[k] = v

    def missing_critical(self) -> list[str]:
        return [s for s in config.CRITICAL_SLOTS if s not in self.slots]

    # --------------------------------------------------------------- history
    def add_turn(self, role: str, content: str):
        self.history.append({"role": role, "content": content})
        self.history = self.history[-config.MAX_HISTORY_TURNS:]

    def history_text(self) -> str:
        if not self.history:
            return "(no previous turns)"
        return "\n".join(f"{t['role'].upper()}: {t['content']}" for t in self.history)

    def known_facts_text(self) -> str:
        if not self.slots:
            return "(nothing collected yet)"
        return "\n".join(f"- {k}: {v}" for k, v in self.slots.items())

    def reset(self):
        self.__init__()
