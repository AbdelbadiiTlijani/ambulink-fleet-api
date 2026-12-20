import pytest


def test_register_ambulance(client):
    response = client.post("/ambulances", json={"id": "AMB-0042", "status": "available"})
    assert response.status_code == 201
    body = response.json()
    assert body["id"] == "AMB-0042"
    assert body["status"] == "available"
    assert body["latitude"] is None
    assert body["position_updated_at"] is None


def test_register_duplicate_returns_409(client, ambulance):
    response = client.post("/ambulances", json={"id": ambulance["id"]})
    assert response.status_code == 409


@pytest.mark.parametrize(
    "payload",
    [
        {"id": "ambulance-1"},  # wrong id format
        {"id": "AMB-0001", "status": "flying"},  # unknown status
        {"id": "AMB-0001", "patient": "x"},  # unknown field rejected
        {},
    ],
)
def test_register_rejects_invalid_payload(client, payload):
    assert client.post("/ambulances", json=payload).status_code == 422


def test_get_ambulance(client, ambulance):
    response = client.get(f"/ambulances/{ambulance['id']}")
    assert response.status_code == 200
    assert response.json()["id"] == ambulance["id"]


def test_get_unknown_ambulance_returns_404(client):
    assert client.get("/ambulances/AMB-9999").status_code == 404


def test_get_with_malformed_id_returns_422(client):
    assert client.get("/ambulances/not-an-id").status_code == 422


def test_update_location_and_status(client, ambulance):
    response = client.patch(
        f"/ambulances/{ambulance['id']}/location",
        json={"latitude": 36.8065, "longitude": 10.1815, "status": "en_route"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["latitude"] == pytest.approx(36.8065)
    assert body["longitude"] == pytest.approx(10.1815)
    assert body["status"] == "en_route"
    assert body["position_updated_at"] is not None

    # The update is persisted, not only echoed.
    stored = client.get(f"/ambulances/{ambulance['id']}").json()
    assert stored["status"] == "en_route"
    assert stored["latitude"] == pytest.approx(36.8065)


def test_update_location_keeps_status_when_omitted(client, ambulance):
    response = client.patch(
        f"/ambulances/{ambulance['id']}/location", json={"latitude": 1, "longitude": 2}
    )
    assert response.json()["status"] == "available"


@pytest.mark.parametrize(
    "payload",
    [
        {"latitude": 91, "longitude": 10},
        {"latitude": 36, "longitude": -181},
        {"latitude": "north", "longitude": 10},
        {"latitude": 36},
    ],
)
def test_update_location_rejects_invalid_coordinates(client, ambulance, payload):
    response = client.patch(f"/ambulances/{ambulance['id']}/location", json=payload)
    assert response.status_code == 422


def test_update_location_of_unknown_ambulance_returns_404(client):
    response = client.patch("/ambulances/AMB-9999/location", json={"latitude": 1, "longitude": 1})
    assert response.status_code == 404


def test_list_with_filter_and_pagination(client):
    for i in range(1, 6):
        client.post("/ambulances", json={"id": f"AMB-000{i}"})
    client.patch(
        "/ambulances/AMB-0002/location", json={"latitude": 1, "longitude": 1, "status": "on_site"}
    )

    everything = client.get("/ambulances").json()
    assert everything["total"] == 5
    assert [a["id"] for a in everything["items"]][:2] == ["AMB-0001", "AMB-0002"]

    page = client.get("/ambulances", params={"limit": 2, "offset": 2}).json()
    assert [a["id"] for a in page["items"]] == ["AMB-0003", "AMB-0004"]

    on_site = client.get("/ambulances", params={"status": "on_site"}).json()
    assert on_site["total"] == 1
    assert on_site["items"][0]["id"] == "AMB-0002"


def test_list_rejects_oversized_page(client):
    assert client.get("/ambulances", params={"limit": 501}).status_code == 422
