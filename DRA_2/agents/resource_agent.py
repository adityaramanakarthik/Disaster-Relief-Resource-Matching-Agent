from __future__ import annotations

from typing import Dict

from core.types import ResourceItem


class ResourceAgent:
    def __init__(self) -> None:
        self._inventory: Dict[str, ResourceItem] = {}

    def add_or_update_resource(self, resource: ResourceItem) -> None:
        self._inventory[resource.id] = resource
        print(f"ResourceAgent.add_or_update_resource: resource_id={resource.id} name={resource.name} qty={resource.quantity} location={resource.location}")

    def get_inventory_snapshot(self) -> Dict[str, ResourceItem]:
        snapshot = {resource_id: resource.model_copy(deep=True) for resource_id, resource in self._inventory.items()}
        print(f"ResourceAgent.get_inventory_snapshot: returning {len(snapshot)} resources")
        return snapshot
