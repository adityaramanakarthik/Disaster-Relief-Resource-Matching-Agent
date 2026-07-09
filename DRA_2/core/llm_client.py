from __future__ import annotations

import json
import os
import time
from typing import Any, Dict, Optional

import requests
from pydantic import ValidationError

from .types import DisasterRequest, MatchResult, ResourceItem


class LLMClient:
    def __init__(self, endpoint: str | None = None, model: str = "llama3.2") -> None:
        self.endpoint = endpoint or os.getenv("OLLAMA_ENDPOINT", "http://localhost:11434")
        self.model = model
        self.timeout = 20

    def _build_payload(self, request: DisasterRequest, resources: list[ResourceItem]) -> Dict[str, Any]:
        return {
            "model": self.model,
            "format": "json",
            "stream": False,
            "messages": [
                {
                    "role": "system",
                    "content": (
                        "You are a disaster relief allocation evaluator. "
                        "Evaluate whether the proposed resource is appropriate for the request. "
                        "Return only a strict JSON object matching this schema: "
                        '{"request_id":"string","resource_id":"string","quantity_allocated":"integer",'
                        '"confidence_reasoning":"string","status":"string"}. '
                        "Use the status 'allocated' if the match is appropriate and 'rejected' otherwise."
                    ),
                },
                {
                    "role": "user",
                    "content": json.dumps(
                        {
                            "request": request.model_dump(),
                            "candidate_resources": [resource.model_dump() for resource in resources],
                        }
                    ),
                },
            ],
        }

    def _fallback_evaluate_match(self, request: DisasterRequest, resources: list[ResourceItem]) -> MatchResult:
        if not resources:
            return MatchResult(
                request_id=request.id,
                resource_id="",
                quantity_allocated=0,
                confidence_reasoning="No candidate resource available for the request.",
                status="rejected",
            )
        print(f"LLMClient._fallback_evaluate_match: request={request.id}, candidate_count={len(resources)}")

        resource = resources[0]
        request_text = request.requested_resource.lower()
        resource_text = resource.name.lower()
        location_match = resource.location.lower() == request.location.lower()
        category_match = resource.category.lower() in {request_text, "medical", "food", "shelter"}
        semantic_match = request_text in resource_text or resource_text in request_text or (
            request_text in {"oxygen cylinder", "oxygen"} and "oxygen" in resource_text
        ) or (request_text in {"ration", "rations", "food"} and ("ration" in resource_text or "food" in resource_text))

        if location_match and (category_match or semantic_match):
            quantity_allocated = min(request.quantity_needed, resource.quantity)
            return MatchResult(
                request_id=request.id,
                resource_id=resource.id,
                quantity_allocated=quantity_allocated,
                confidence_reasoning="Fallback validation accepted the match because the resource location and type are compatible with the request.",
                status="allocated",
            )

        return MatchResult(
            request_id=request.id,
            resource_id=resource.id,
            quantity_allocated=0,
            confidence_reasoning="Fallback validation rejected the match because the resource location or type is incompatible with the request.",
            status="rejected",
        )

    def evaluate_match(self, request: DisasterRequest, resources: list[ResourceItem]) -> MatchResult:
        print(f"LLMClient.evaluate_match: request={request.id}, candidates={[r.id for r in resources]}")
        last_error: Optional[Exception] = None
        for attempt in range(3):
            try:
                payload = self._build_payload(request, resources)
                print(f"LLMClient: sending payload to {self.endpoint}/api/chat (attempt {attempt+1})")
                response = requests.post(
                    f"{self.endpoint}/api/chat",
                    json=payload,
                    timeout=self.timeout,
                )
                response.raise_for_status()
                data = response.json()
                content = data.get("message", {}).get("content", "")
                if not content:
                    raise ValueError("Empty response from Ollama")
                parsed = json.loads(content)
                result = MatchResult(**parsed)
                print(f"LLMClient: received result status={result.status} quantity={result.quantity_allocated}")
                if result.status not in {"allocated", "rejected"}:
                    raise ValueError("Invalid status returned by LLM")
                return result
            except (requests.RequestException, ValueError, json.JSONDecodeError, ValidationError) as exc:
                last_error = exc
                print(f"LLMClient: attempt {attempt+1} failed: {exc}")
                time.sleep(0.5 * (attempt + 1))

        print("LLMClient: falling back to local evaluation")
        return self._fallback_evaluate_match(request, resources)
