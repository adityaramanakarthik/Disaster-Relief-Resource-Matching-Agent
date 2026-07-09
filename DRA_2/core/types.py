from __future__ import annotations

from pydantic import BaseModel, Field, field_validator


class ResourceItem(BaseModel):
    id: str
    name: str
    category: str
    quantity: int = Field(ge=0)
    location: str


class DisasterRequest(BaseModel):
    id: str
    victim_group: str
    description: str
    requested_resource: str
    quantity_needed: int = Field(ge=1)
    location: str
    urgency_level: int = Field(ge=1, le=5)

    @field_validator("requested_resource")
    @classmethod
    def validate_requested_resource(cls, value: str) -> str:
        return value.strip().lower()


class MatchResult(BaseModel):
    request_id: str
    resource_id: str
    quantity_allocated: int = Field(ge=0)
    confidence_reasoning: str
    status: str
