from __future__ import annotations

import logging
import time
from typing import Optional

from agents.receiver import ReceiverAgent
from agents.resource_agent import ResourceAgent
from core.matching_engine import MatchingEngine
from core.state_manager import StateManager
from core.types import DisasterRequest, MatchResult, ResourceItem


class Orchestrator:
    def __init__(self, state_manager: Optional[StateManager] = None, receiver: Optional[ReceiverAgent] = None, resource_agent: Optional[ResourceAgent] = None) -> None:
        self.logger = logging.getLogger("orchestrator")
        self.state_manager = state_manager or StateManager()
        self.receiver = receiver or ReceiverAgent()
        self.resource_agent = resource_agent or ResourceAgent()
        self.matching_engine = MatchingEngine(state_manager=self.state_manager)

    def bootstrap_inventory(self, resources: list[ResourceItem]) -> None:
        print(f"Orchestrator.bootstrap_inventory: loading {len(resources)} resources into state")
        self.state_manager.load_initial_state(resources)
        for resource in resources:
            self.resource_agent.add_or_update_resource(resource)

    def process_once(self, incoming_request: DisasterRequest) -> MatchResult | None:
        print(f"Orchestrator.process_once: processing request id={incoming_request.id} resource={incoming_request.requested_resource}")
        result = self.matching_engine.process_request(incoming_request)
        if result is None:
            self.logger.warning("No allocation produced for request %s", incoming_request.id)
            print(f"Orchestrator: no allocation for request {incoming_request.id}")
            return None
        self.logger.info("Allocated %s units from %s for %s", result.quantity_allocated, result.resource_id, result.request_id)
        print(f"Orchestrator: allocated {result.quantity_allocated} of {result.resource_id} to {result.request_id}")
        return result

    def run(self, interval_seconds: float = 1.0, max_iterations: Optional[int] = None) -> None:
        iteration = 0
        while max_iterations is None or iteration < max_iterations:
            pending_requests = self.receiver.get_pending_requests()
            for request in pending_requests:
                self.process_once(request)
            iteration += 1
            if max_iterations is not None and iteration >= max_iterations:
                break
            time.sleep(interval_seconds)
