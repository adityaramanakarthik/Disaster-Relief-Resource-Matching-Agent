from pathlib import Path

from app import create_app
from core.resource_store import ResourceStore
from core.types import ResourceItem


def test_resource_store_persists_add_and_remove(tmp_path: Path) -> None:
    store_path = tmp_path / "resources.json"
    store = ResourceStore(resource_file_path=str(store_path))

    initial = store.load_resources()
    assert initial == []

    store.save_resources([
        ResourceItem(id="res-1", name="Oxygen Cylinder", category="medical", quantity=10, location="Zone A")
    ])

    loaded = store.load_resources()
    assert len(loaded) == 1
    assert loaded[0].id == "res-1"

    store.add_resource(ResourceItem(id="res-2", name="Blankets", category="shelter", quantity=20, location="Zone A"))
    assert len(store.load_resources()) == 2

    store.remove_resource("res-1")
    remaining_ids = [resource.id for resource in store.load_resources()]
    assert remaining_ids == ["res-2"]


def test_home_page_shows_resource_database_controls(tmp_path: Path) -> None:
    store_path = tmp_path / "resources.json"
    app = create_app(resource_store_path=str(store_path))
    client = app.test_client()

    response = client.get("/")

    assert response.status_code == 200
    assert b"Resource Inventory" in response.data
    assert b"Add Resource" in response.data
