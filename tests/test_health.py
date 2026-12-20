from app import db


def test_liveness(client):
    response = client.get("/health/live")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_readiness_when_database_is_up(client):
    response = client.get("/health/ready")
    assert response.status_code == 200
    assert response.json()["checks"]["database"] == "up"


def test_readiness_when_database_is_down(client, monkeypatch):
    def broken():
        raise ConnectionError("database unreachable")

    monkeypatch.setattr(db, "check_database", broken)
    response = client.get("/health/ready")
    assert response.status_code == 503
    assert response.json()["checks"]["database"] == "down"


def test_liveness_ignores_database_outage(client, monkeypatch):
    monkeypatch.setattr(db, "check_database", lambda: (_ for _ in ()).throw(ConnectionError()))
    assert client.get("/health/live").status_code == 200


def test_metrics_use_route_templates(client, ambulance):
    client.get("/ambulances/AMB-0001")
    client.get("/ambulances/AMB-9999")
    body = client.get("/metrics").text
    assert 'route="/ambulances/{ambulance_id}"' in body
    assert "AMB-0001" not in body  # no unbounded label cardinality
    assert "http_request_duration_seconds_bucket" in body


def test_request_id_is_echoed(client):
    response = client.get("/health/live", headers={"x-request-id": "abc123"})
    assert response.headers["x-request-id"] == "abc123"
