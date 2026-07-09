from __future__ import annotations

import json
from typing import Any, Dict, Optional

from core.types import DisasterRequest


class ReceiverAgent:
    def __init__(self) -> None:
        self._pending: list[DisasterRequest] = []

    def ingest_request(self, payload: Dict[str, Any] | str) -> DisasterRequest:
        if isinstance(payload, str):
            data = json.loads(payload)
        else:
            data = payload

        request = DisasterRequest(
            id=str(data.get("id", "req-auto")),
            victim_group=str(data.get("victim_group", "unknown")),
            description=str(data.get("description", "")),
            requested_resource=str(data.get("requested_resource", "")),
            quantity_needed=int(data.get("quantity_needed", 1)),
            location=str(data.get("location", "unknown")),
            urgency_level=int(data.get("urgency_level", 1)),
        )
        self._pending.append(request)
        print(f"ReceiverAgent.ingest_request: received request id={request.id} resource={request.requested_resource} qty={request.quantity_needed} location={request.location} urgency={request.urgency_level}")
        return request

    def get_pending_requests(self) -> list[DisasterRequest]:
        pending = list(self._pending)
        print(f"ReceiverAgent.get_pending_requests: returning {len(pending)} pending request(s)")
        self._pending.clear()
        return pending
