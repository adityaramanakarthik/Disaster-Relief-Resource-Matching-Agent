from app import create_app


def test_subsequent_request_does_not_reuse_exhausted_resource(tmp_path) -> None:
    resource_path = tmp_path / "resources.json"
    app = create_app(resource_store_path=str(resource_path))
    client = app.test_client()

    first_response = client.post(
        "/submit",
        data={
            "victim_group": "hospital",
            "description": "Need oxygen cylinders urgently",
            "requested_resource": "oxygen cylinder",
            "quantity_needed": "50",
            "location": "Zone A",
            "urgency_level": "5",
        },
    )

    second_response = client.post(
        "/submit",
        data={
            "victim_group": "hospital",
            "description": "Need oxygen cylinders urgently again",
            "requested_resource": "oxygen cylinder",
            "quantity_needed": "1",
            "location": "Zone A",
            "urgency_level": "5",
        },
    )

    assert first_response.status_code == 200
    assert b"Allocation Result" in first_response.data
    assert second_response.status_code == 200
    assert b"Allocation Result" not in second_response.data
