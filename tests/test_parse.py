import pytest

from pigeon.models import parse_event


def test_extra_field_stays_on_the_stored_body():
    event = parse_event(
        {
            "type": "race",
            "race_id": "demo",
            "release_at": "2026-06-01T07:00:00Z",
            "entries": [{"ring": "UA-26-0001", "loft_id": "loft-a", "note": "kept"}],
            "distances_m": {"loft-a": 60000},
            "note": "ignored",
        }
    )
    assert event["note"] == "ignored"
    assert event["entries"][0]["note"] == "kept"


def test_integral_floats_become_ints():
    event = parse_event(
        {
            "type": "arrival",
            "timer_id": "t1",
            "seq": 1.0,
            "race_id": "demo",
            "ring": "UA-26-0001",
            "clock": "2026-06-01T08:00:00+00:00",
        }
    )
    race = parse_event(
        {
            "type": "race",
            "race_id": "demo",
            "release_at": "2026-06-01T07:00:00Z",
            "entries": [{"ring": "UA-26-0001", "loft_id": "loft-a"}],
            "distances_m": {"loft-a": 60000.0},
        }
    )
    assert event["seq"] == 1
    assert isinstance(event["seq"], int)
    assert event["clock"] == "2026-06-01T08:00:00+00:00"
    assert race["distances_m"] == {"loft-a": 60000}


def test_each_type_parses():
    assert parse_event(
        {"type": "power_on", "timer_id": "t1", "seq": 1, "clock": "1970-01-01T00:00:00Z"}
    )["type"] == "power_on"
    check = parse_event(
        {
            "type": "clock_check",
            "timer_id": "t1",
            "seq": 2,
            "clock": "1970-01-01T01:00:00Z",
            "true_time": "2026-06-01T08:00:00Z",
        }
    )
    assert check["true_time"] == "2026-06-01T08:00:00Z"
    replaced = parse_event({"type": "ring_replaced", "old_ring": "A", "new_ring": "B", "note": "x"})
    assert replaced["note"] == "x"


@pytest.mark.parametrize(
    "body",
    [
        None,
        [],
        {"type": "weather"},
        {"type": "arrival", "timer_id": "t1", "seq": 1.5, "race_id": "demo", "ring": "A", "clock": "2026-06-01T08:00:00Z"},
        {"type": "arrival", "timer_id": "t1", "seq": True, "race_id": "demo", "ring": "A", "clock": "2026-06-01T08:00:00Z"},
        {"type": "arrival", "timer_id": "t1", "seq": 1, "race_id": "demo", "ring": "A", "clock": "2026-06-01T08:00:00"},
        {
            "type": "race",
            "race_id": "demo",
            "release_at": "2026-06-01T07:00:00Z",
            "entries": [{"ring": "A", "loft_id": "loft-a"}],
            "distances_m": {"loft-a": 60000.5},
        },
        {"type": "race", "race_id": "demo"},
        {"type": "ring_replaced", "old_ring": 1, "new_ring": "B"},
    ],
)
def test_bad_events_raise(body):
    with pytest.raises(ValueError):
        parse_event(body)
