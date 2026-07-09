from __future__ import annotations

from typing import List, Optional

from .llm_client import LLMClient
from .state_manager import StateManager
from .types import DisasterRequest, MatchResult, ResourceItem


class MatchingEngine:
    def __init__(self, state_manager: StateManager, llm_client: Optional[LLMClient] = None) -> None:
        self.state_manager = state_manager
        self.llm_client = llm_client or LLMClient()

    def _resource_matches(self, request: DisasterRequest, resource: ResourceItem) -> bool:
        if resource.quantity <= 0:
            return False
        if resource.location.lower() != request.location.lower():
            return False
        if resource.category.lower() == "medical" and request.requested_resource.lower() in {"oxygen cylinder", "oxygen"}:
            return resource.name.lower().find("oxygen") >= 0
        if resource.category.lower() == "food" and request.requested_resource.lower() in {"ration", "rations", "food"}:
            return resource.name.lower().find("ration") >= 0 or resource.name.lower().find("food") >= 0
        return resource.category.lower() == request.requested_resource.lower() or resource.name.lower().find(request.requested_resource.lower()) >= 0

    def process_request(self, request: DisasterRequest) -> Optional[MatchResult]:
        self.state_manager.add_request(request)
        available_resources = [
            resource for resource in self.state_manager.get_available_inventory().values()
            if self._resource_matches(request, resource)
        ]
        print(f"MatchingEngine.process_request: request={request.id} looking for '{request.requested_resource}' qty={request.quantity_needed} in {request.location}")
        print(f"MatchingEngine: found {len(available_resources)} candidate(s): {[r.id for r in available_resources]}")
        if not available_resources:
            return None
        best_resource = max(available_resources, key=lambda item: item.quantity)
        print(f"MatchingEngine: selected best_resource={best_resource.id} (qty={best_resource.quantity})")
        candidate_resources = [best_resource]
        llm_result = self.llm_client.evaluate_match(request, candidate_resources)
        if llm_result.status != "allocated":
            print(f"MatchingEngine: LLM rejected candidate for request {request.id}: {llm_result.confidence_reasoning}")
            return None

        allocated_qty = min(request.quantity_needed, best_resource.quantity)
        print(f"MatchingEngine: allocating {allocated_qty} from {best_resource.id} for request {request.id}")
        self.state_manager.allocate_resource(best_resource.id, allocated_qty)
        self.state_manager.mark_request_fulfilled(request.id)
        return MatchResult(
            request_id=request.id,
            resource_id=best_resource.id,
            quantity_allocated=allocated_qty,
            confidence_reasoning=llm_result.confidence_reasoning,
            status="allocated",
        )
