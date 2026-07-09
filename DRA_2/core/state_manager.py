from __future__ import annotations

import threading
from typing import Dict, List

from .types import DisasterRequest, ResourceItem


class AllocationLogEntry(dict):
    pass


class StateManager:
    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._inventory: Dict[str, ResourceItem] = {}
        self._pending_requests: Dict[str, DisasterRequest] = {}
        self._fulfilled_requests: Dict[str, DisasterRequest] = {}
        self._allocation_log: List[Dict[str, object]] = []

    def load_initial_state(self, resources: List[ResourceItem]) -> None:
        with self._lock:
            self._inventory = {resource.id: resource for resource in resources}
            self._pending_requests.clear()
            self._fulfilled_requests.clear()
            self._allocation_log.clear()

    def allocate_resource(self, resource_id: str, qty: int) -> ResourceItem | None:
        with self._lock:
            resource = self._inventory.get(resource_id)
            if resource is None:
                return None
            if qty < 0:
                raise ValueError("Allocation quantity cannot be negative")
            if resource.quantity < qty:
                return None
            resource.quantity -= qty
            self._inventory[resource_id] = resource
            self._allocation_log.append({
                "resource_id": resource_id,
                "quantity": qty,
                "remaining": resource.quantity,
            })
            return resource

    def add_request(self, request: DisasterRequest) -> None:
        with self._lock:
            self._pending_requests[request.id] = request

    def mark_request_fulfilled(self, request_id: str) -> None:
        with self._lock:
            request = self._pending_requests.pop(request_id, None)
            if request is not None:
                self._fulfilled_requests[request_id] = request

    def get_pending_requests(self) -> List[DisasterRequest]:
        with self._lock:
            return list(self._pending_requests.values())

    def get_available_inventory(self) -> Dict[str, ResourceItem]:
        with self._lock:
            return {resource_id: resource.model_copy(deep=True) for resource_id, resource in self._inventory.items()}

    def get_allocation_log(self) -> List[Dict[str, object]]:
        with self._lock:
            return list(self._allocation_log)
