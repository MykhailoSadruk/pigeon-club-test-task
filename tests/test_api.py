import pytest
from fastapi.testclient import TestClient

from pigeon.db import connect

pytestmark = pytest.mark.integration


@pytest.fixture
def client():
    from pigeon.main import app

    with TestClient(app) as test_client:
        with connect() as connection:
            connection.execute("truncate events")
            connection.commit()
        yield test_client


def test_happy_path_stores_one_arrival(client):
    race = client.post(
        "/events",
        json={
            "type": "race",
            "race_id": "demo-season-1",
            "release_at": "2026-06-01T07:00:00Z",
            "entries": [{"ring": "UA-26-0001", "loft_id": "loft-a"}],
            "distances_m": {"loft-a": 60000},
            "note": "ignored",
        },
    )
    arrival = client.post(
        "/events",
        json={
            "type": "arrival",
            "timer_id": "t1",
            "seq": 1,
            "race_id": "demo-season-1",
            "ring": "UA-26-0001",
            "clock": "2026-06-01T08:00:00Z",
        },
    )
    repeat = client.post(
        "/events",
        json={
            "type": "arrival",
            "timer_id": "t1",
            "seq": 1.0,
            "race_id": "demo-season-1",
            "ring": "UA-26-0001",
            "clock": "2026-06-01T08:00:00Z",
        },
    )

    assert race.status_code == 200
    assert arrival.status_code == 200
    assert repeat.status_code == 200
    assert client.get("/health").status_code == 200
    assert client.get("/races/demo-season-1/results").json() == [
        {"ring": "UA-26-0001", "speed_m_per_min": 1000.0}
    ]
    assert client.get("/races/missing/results").json() == []


def test_bad_events_are_400(client):
    naive = client.post(
        "/events",
        json={
            "type": "arrival",
            "timer_id": "t1",
            "seq": 1,
            "race_id": "demo-season-1",
            "ring": "UA-26-0001",
            "clock": "2026-06-01T08:00:00",
        },
    )
    unknown = client.post("/events", json={"type": "weather"})
    fractional = client.post(
        "/events",
        json={
            "type": "race",
            "race_id": "bad-meters",
            "release_at": "2026-06-01T07:00:00Z",
            "entries": [{"ring": "UA-26-0001", "loft_id": "loft-a"}],
            "distances_m": {"loft-a": 60000.5},
        },
    )
    invalid = client.post("/events", content=b"{", headers={"content-type": "application/json"})

    assert naive.status_code == 400
    assert unknown.status_code == 400
    assert fractional.status_code == 400
    assert invalid.status_code == 400
