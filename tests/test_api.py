"""One test per acceptance criterion in SPEC.md (A1-A8).

Expected values come from SPEC.md, never from the implementation.
"""

import pytest
from fastapi.testclient import TestClient

from sensor_api.main import app, reset_store

client = TestClient(app)


@pytest.fixture(autouse=True)
def clear_store():
    """Clear the stored readings before each test."""
    reset_store()
    yield
    reset_store()


def test_A1_post_reading_returns_201_with_id_1_and_is_listed():
    """A1: empty store, POST {t1, 21.5, C} -> 201, id 1, and GET /readings has it."""
    response = client.post(
        "/readings", json={"sensor_id": "t1", "value": 21.5, "unit": "C"}
    )
    assert response.status_code == 201
    body = response.json()
    assert body["id"] == 1
    assert body["sensor_id"] == "t1"
    assert body["value"] == 21.5
    assert body["unit"] == "C"

    listed = client.get("/readings")
    assert listed.status_code == 200
    assert listed.json() == [{"id": 1, "sensor_id": "t1", "value": 21.5, "unit": "C"}]


def test_A2_unit_F_is_rejected_with_422():
    """A2: unit "F" -> 422."""
    response = client.post(
        "/readings", json={"sensor_id": "t1", "value": 21.5, "unit": "F"}
    )
    assert response.status_code == 422


def test_A3_missing_value_is_rejected_with_422():
    """A3: value missing -> 422."""
    response = client.post("/readings", json={"sensor_id": "t1", "unit": "C"})
    assert response.status_code == 422


def test_A4_value_above_range_is_rejected_with_422():
    """A4: value 5000 -> 422."""
    response = client.post(
        "/readings", json={"sensor_id": "t1", "value": 5000, "unit": "C"}
    )
    assert response.status_code == 422


def test_A5_filter_by_sensor_id_returns_only_that_sensor():
    """A5: after t1 21.5 C, h1 40 %, t1 22.5 C -> ?sensor_id=t1 gives [21.5, 22.5]."""
    client.post("/readings", json={"sensor_id": "t1", "value": 21.5, "unit": "C"})
    client.post("/readings", json={"sensor_id": "h1", "value": 40, "unit": "%"})
    client.post("/readings", json={"sensor_id": "t1", "value": 22.5, "unit": "C"})

    response = client.get("/readings", params={"sensor_id": "t1"})
    assert response.status_code == 200
    assert [r["value"] for r in response.json()] == [21.5, 22.5]


def test_A6_stats_returns_count_min_max_mean():
    """A6: after t1 20, 22, 27 -> count 3, min 20, max 27, mean 23.0."""
    for value in (20, 22, 27):
        client.post("/readings", json={"sensor_id": "t1", "value": value, "unit": "C"})

    response = client.get("/stats/t1")
    assert response.status_code == 200
    body = response.json()
    assert body["count"] == 3
    assert body["min"] == 20
    assert body["max"] == 27
    assert body["mean"] == 23.0


def test_A7_stats_for_unknown_sensor_returns_404():
    """A7: GET /stats/nope -> 404."""
    response = client.get("/stats/nope")
    assert response.status_code == 404


def test_A8_dashboard_escapes_user_text():
    """A8: sensor_id "<b>x</b>" is shown as text on the dashboard, not as HTML."""
    client.post(
        "/readings", json={"sensor_id": "<b>x</b>", "value": 21.5, "unit": "C"}
    )

    response = client.get("/")
    assert response.status_code == 200
    page = response.text
    assert "&lt;b&gt;x&lt;/b&gt;" in page
    assert "<b>x</b>" not in page
