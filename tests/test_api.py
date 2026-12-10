import pytest

from pigeon.db import connect

pytestmark = pytest.mark.integration


@pytest.fixture
def client():
    from fastapi.testclient import TestClient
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
    assert race.json() == {"status": "accepted"}
    assert arrival.status_code == 200
    assert arrival.json() == {"status": "accepted"}
    assert repeat.status_code == 200
    assert repeat.json() == {"status": "duplicate"}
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


def test_same_body_is_duplicate_and_results_stay(client):
    client.post(
        "/events",
        json={
            "type": "race",
            "race_id": "demo-season-1",
            "release_at": "2026-06-01T07:00:00Z",
            "entries": [{"ring": "UA-26-0001", "loft_id": "loft-a"}],
            "distances_m": {"loft-a": 60000},
        },
    )
    client.post(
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
    repeated = client.post(
        "/events",
        content=(
            b'{ "clock" : "2026-06-01T08:00:00Z", "ring" : "UA-26-0001",'
            b' "race_id" : "demo-season-1", "seq" : 1, "timer_id" : "t1",'
            b' "type" : "arrival" }'
        ),
        headers={"content-type": "application/json"},
    )

    assert repeated.status_code == 200
    assert repeated.json() == {"status": "duplicate"}
    assert client.get("/races/demo-season-1/results").json() == [
        {"ring": "UA-26-0001", "speed_m_per_min": 1000.0}
    ]


def test_different_body_same_key_is_conflict(client):
    client.post(
        "/events",
        json={
            "type": "race",
            "race_id": "demo-season-1",
            "release_at": "2026-06-01T07:00:00Z",
            "entries": [{"ring": "UA-26-0001", "loft_id": "loft-a"}],
            "distances_m": {"loft-a": 60000},
        },
    )
    client.post(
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
    conflict = client.post(
        "/events",
        json={
            "type": "arrival",
            "timer_id": "t1",
            "seq": 1,
            "race_id": "demo-season-1",
            "ring": "UA-26-0001",
            "clock": "2026-06-01T08:30:00Z",
        },
    )

    assert conflict.status_code == 409
    assert conflict.json() == {"status": "conflict"}
    assert client.get("/races/demo-season-1/results").json() == [
        {"ring": "UA-26-0001", "speed_m_per_min": 1000.0}
    ]
