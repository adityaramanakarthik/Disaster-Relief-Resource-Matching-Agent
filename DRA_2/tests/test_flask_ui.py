from app import create_app


def test_home_page_renders_request_form() -> None:
    app = create_app()
    client = app.test_client()

    response = client.get("/")

    assert response.status_code == 200
    assert b"Disaster Relief Request Portal" in response.data
    assert b"Request Support" in response.data


def test_submission_returns_allocation_feedback() -> None:
    app = create_app()
    client = app.test_client()

    response = client.post(
        "/submit",
        data={
            "victim_group": "hospital",
            "description": "Need oxygen cylinders urgently",
            "requested_resource": "oxygen cylinder",
            "quantity_needed": "5",
            "location": "Zone A",
            "urgency_level": "5",
        },
    )

    assert response.status_code == 200
    assert b"Allocation Result" in response.data
    assert b"Processing Live Feed" in response.data
