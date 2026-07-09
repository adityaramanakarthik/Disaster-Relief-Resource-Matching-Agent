import pytest
from core.matching_engine import MatchingEngine
from core.state_manager import StateManager
from core.types import DisasterRequest, ResourceItem


@pytest.fixture
def engine_and_state() -> tuple[MatchingEngine, StateManager]:
    state_manager = StateManager()
    resources = [
        ResourceItem(id="res-1", name="Oxygen Cylinder", category="medical", quantity=50, location="Zone A"),
        ResourceItem(id="res-2", name="Emergency Rations", category="food", quantity=100, location="Zone B"),
    ]
    state_manager.load_initial_state(resources)
    engine = MatchingEngine(state_manager=state_manager)
    return engine, state_manager


def test_urgent_oxygen_request_decrements_inventory_and_returns_valid_match(engine_and_state: tuple[MatchingEngine, StateManager]) -> None:
    engine, state_manager = engine_and_state
    request = DisasterRequest(
        id="req-1",
        victim_group="hospital",
        description="Urgent need for oxygen cylinders",
        requested_resource="oxygen cylinder",
        quantity_needed=10,
        location="Zone A",
        urgency_level=5,
    )

    result = engine.process_request(request)

    assert result is not None
    assert result.request_id == request.id
    assert result.resource_id == "res-1"
    assert result.quantity_allocated == 10
    assert result.status == "allocated"
    assert state_manager.get_available_inventory()["res-1"].quantity == 40


def test_matching_engine_filters_by_category_and_location(engine_and_state: tuple[MatchingEngine, StateManager]) -> None:
    engine, _ = engine_and_state
    request = DisasterRequest(
        id="req-2",
        victim_group="shelter",
        description="Need food for displaced families",
        requested_resource="ration",
        quantity_needed=5,
        location="Zone B",
        urgency_level=3,
    )

    result = engine.process_request(request)

    assert result is not None
    assert result.resource_id == "res-2"
    assert result.quantity_allocated == 5
