from __future__ import annotations

import logging
from pathlib import Path

from agents.orchestrator import Orchestrator
from agents.receiver import ReceiverAgent
from core.types import DisasterRequest, ResourceItem
from core.utils import configure_logging


def build_mock_state() -> tuple[list[ResourceItem], list[DisasterRequest]]:
    resources = [
        ResourceItem(id="res-1", name="Oxygen Cylinder", category="medical", quantity=50, location="Zone A"),
        ResourceItem(id="res-2", name="Emergency Rations", category="food", quantity=100, location="Zone B"),
        ResourceItem(id="res-3", name="First Aid Kit", category="medical", quantity=30, location="Zone A"),
        ResourceItem(id="res-4", name="Blankets", category="shelter", quantity=80, location="Zone A"),
    ]
    requests = [
        DisasterRequest(
            id="req-1",
            victim_group="hospital",
            description="Urgent need for oxygen cylinders",
            requested_resource="oxygen cylinder",
            quantity_needed=10,
            location="Zone A",
            urgency_level=5,
        )
    ]
    return resources, requests


def main() -> None:
    configure_logging(logging.INFO)
    resources, requests = build_mock_state()
    receiver = ReceiverAgent()
    orchestrator = Orchestrator(receiver=receiver)
    orchestrator.bootstrap_inventory(resources)
    for request in requests:
        receiver.ingest_request(request.model_dump())
    orchestrator.run(interval_seconds=0.0, max_iterations=1)


if __name__ == "__main__":
    main()
