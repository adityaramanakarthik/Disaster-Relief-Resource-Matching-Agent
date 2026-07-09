from agents.receiver import ReceiverAgent
from agents.resource_agent import ResourceAgent
from core.types import DisasterRequest, ResourceItem


def test_receiver_parses_structured_request() -> None:
    receiver = ReceiverAgent()
    payload = {
        "victim_group": "clinic",
        "description": "Need blood pressure monitors",
        "requested_resource": "monitor",
        "quantity_needed": 4,
        "location": "Zone A",
        "urgency_level": 4,
    }

    request = receiver.ingest_request(payload)

    assert isinstance(request, DisasterRequest)
    assert request.requested_resource == "monitor"
    assert request.quantity_needed == 4


def test_resource_agent_updates_inventory() -> None:
    resource_agent = ResourceAgent()
    resource = ResourceItem(id="res-3", name="Bandages", category="medical", quantity=20, location="Zone C")

    resource_agent.add_or_update_resource(resource)
    inventory = resource_agent.get_inventory_snapshot()

    assert inventory["res-3"].quantity == 20
