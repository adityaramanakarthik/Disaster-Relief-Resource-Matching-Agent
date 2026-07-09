from __future__ import annotations

import json
from pathlib import Path
from typing import List

from .types import ResourceItem


class ResourceStore:
    def __init__(self, resource_file_path: str | None = None) -> None:
        self.resource_file_path = Path(resource_file_path or "resources.json")
        self.resource_file_path.parent.mkdir(parents=True, exist_ok=True)
        if not self.resource_file_path.exists():
            self.resource_file_path.write_text("[]", encoding="utf-8")

    def load_resources(self) -> List[ResourceItem]:
        data = json.loads(self.resource_file_path.read_text(encoding="utf-8"))
        return [ResourceItem(**item) for item in data]

    def save_resources(self, resources: List[ResourceItem]) -> None:
        payload = [resource.model_dump() for resource in resources]
        self.resource_file_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    def add_resource(self, resource: ResourceItem) -> None:
        resources = self.load_resources()
        resources.append(resource)
        self.save_resources(resources)

    def remove_resource(self, resource_id: str) -> bool:
        resources = self.load_resources()
        filtered = [resource for resource in resources if resource.id != resource_id]
        if len(filtered) == len(resources):
            return False
        self.save_resources(filtered)
        return True
