from decimal import Decimal

from pigeon.scoring import meters_per_minute, score_race

RELEASE = "2026-06-01T07:00:00Z"


def race(race_id="demo", entries=None, distances=None):
    return {
        "type": "race",
        "race_id": race_id,
        "release_at": RELEASE,
        "entries": entries
        if entries is not None
        else [
            {"ring": "UA-26-0001", "loft_id": "loft-a"},
            {"ring": "UA-26-0002", "loft_id": "loft-b"},
        ],
        "distances_m": distances
        if distances is not None
        else {"loft-a": 60000, "loft-b": 45000},
    }


def arrival(timer_id, seq, ring, clock, race_id="demo"):
    return {
        "type": "arrival",
        "timer_id": timer_id,
        "seq": seq,
        "race_id": race_id,
        "ring": ring,
        "clock": clock,
    }


def power_on(timer_id, seq, clock):
    return {"type": "power_on", "timer_id": timer_id, "seq": seq, "clock": clock}


def clock_check(timer_id, seq, clock, true_time):
    return {
        "type": "clock_check",
        "timer_id": timer_id,
        "seq": seq,
        "clock": clock,
        "true_time": true_time,
    }


def replaced(old_ring, new_ring):
    return {"type": "ring_replaced", "old_ring": old_ring, "new_ring": new_ring}


def speeds(events, race_id="demo"):
    return [(row["ring"], row["speed_m_per_min"]) for row in score_race(events, race_id)]


def one_bird(ring="UA-26-0001", loft_id="loft-a", distance=60000):
    return race(
        entries=[{"ring": ring, "loft_id": loft_id}],
        distances={loft_id: distance},
    )


def power_cut_events():
    return [
        race(),
        arrival("t1", 1, "UA-26-0001", "2026-06-01T08:00:00Z"),
        power_on("t2", 10, "1970-01-01T00:00:00Z"),
        arrival("t2", 11, "UA-26-0002", "1970-01-01T00:30:00Z"),
        clock_check("t2", 12, "1970-01-01T01:00:00Z", "2026-06-01T08:00:00Z"),
    ]


def test_power_cut_example():
    assert speeds(power_cut_events()) == [
        ("UA-26-0002", Decimal("1500.00")),
        ("UA-26-0001", Decimal("1000.00")),
    ]


def test_duplicate_timer_seq_keeps_first_payload():
    first = arrival("t1", 1, "UA-26-0001", "2026-06-01T08:00:00Z")
    second = arrival("t1", 1, "UA-26-0001", "2026-06-01T08:30:00Z")
    assert speeds([one_bird(), first, second]) == [
        ("UA-26-0001", Decimal("1000.00")),
    ]
    assert speeds([one_bird(), second]) == [
        ("UA-26-0001", Decimal("666.67")),
    ]


def test_http_order_does_not_matter():
    assert speeds(list(reversed(power_cut_events()))) == [
        ("UA-26-0002", Decimal("1500.00")),
        ("UA-26-0001", Decimal("1000.00")),
    ]


def test_race_event_after_arrivals():
    events = power_cut_events()
    race_event = events.pop(0)
    events.append(race_event)
    assert speeds(events) == [
        ("UA-26-0002", Decimal("1500.00")),
        ("UA-26-0001", Decimal("1000.00")),
    ]


def test_arrival_before_release_ignored():
    events = [
        one_bird(),
        arrival("t1", 1, "UA-26-0001", "2026-06-01T06:30:00Z"),
        arrival("t1", 2, "UA-26-0001", "2026-06-01T08:00:00Z"),
    ]
    assert speeds(events) == [("UA-26-0001", Decimal("1000.00"))]


def test_equal_to_release_is_not_a_finish():
    events = [
        one_bird(),
        arrival("t1", 1, "UA-26-0001", "2026-06-01T07:00:00Z"),
    ]
    assert speeds(events) == []


def test_repeat_arrival_keeps_earliest():
    events = [
        one_bird(),
        arrival("t1", 1, "UA-26-0001", "2026-06-01T08:00:00Z"),
        arrival("t1", 2, "UA-26-0001", "2026-06-01T08:30:00Z"),
    ]
    assert speeds(events) == [("UA-26-0001", Decimal("1000.00"))]


def test_unknown_bird_omitted():
    events = [
        one_bird(),
        arrival("t1", 1, "UA-26-9999", "2026-06-01T07:10:00Z"),
    ]
    assert speeds(events) == []


def test_uncalibrated_segment_omitted():
    events = [
        one_bird(),
        power_on("t1", 1, "1970-01-01T00:00:00Z"),
        arrival("t1", 2, "UA-26-0001", "1970-01-01T00:10:00Z"),
    ]
    assert speeds(events) == []


def test_segment_zero_clock_check_overrides_zero_offset():
    events = [
        one_bird(),
        clock_check("t1", 1, "2026-06-01T06:00:00Z", "2026-06-01T06:00:02Z"),
        arrival("t1", 2, "UA-26-0001", "2026-06-01T08:00:00Z"),
    ]
    assert speeds(events) == [("UA-26-0001", Decimal("999.44"))]


def test_second_power_cycle_uses_its_own_check():
    events = [
        one_bird(),
        power_on("t1", 1, "1970-01-01T00:00:00Z"),
        clock_check("t1", 2, "1970-01-01T01:00:00Z", "2026-06-01T06:00:00Z"),
        arrival("t1", 3, "UA-26-0001", "1970-01-01T02:00:00Z"),
        power_on("t1", 4, "1970-01-01T00:00:00Z"),
        clock_check("t1", 5, "1970-01-01T00:30:00Z", "2026-06-01T08:00:00Z"),
        arrival("t1", 6, "UA-26-0001", "1970-01-01T00:30:00Z"),
    ]
    assert speeds(events) == [("UA-26-0001", Decimal("1000.00"))]


def test_seq_gap_does_not_invent_power_on():
    events = [
        one_bird(),
        arrival("t1", 1, "UA-26-0001", "2026-06-01T09:00:00Z"),
        arrival("t1", 5, "UA-26-0001", "2026-06-01T08:00:00Z"),
    ]
    assert speeds(events) == [("UA-26-0001", Decimal("1000.00"))]


def test_ring_chain():
    events = [
        one_bird(ring="A"),
        replaced("A", "B"),
        replaced("B", "C"),
        arrival("t1", 1, "C", "2026-06-01T08:00:00Z"),
    ]
    assert speeds(events) == [("A", Decimal("1000.00"))]


def test_late_ring_replacement():
    events = [
        arrival("t1", 1, "UA-26-0099", "2026-06-01T07:20:00Z"),
        one_bird(ring="UA-26-0003", loft_id="loft-c", distance=30000),
        replaced("UA-26-0003", "UA-26-0099"),
    ]
    assert speeds(events) == [("UA-26-0003", Decimal("1500.00"))]


def test_forgotten_ring_replacement():
    events = [
        one_bird(ring="UA-26-0003", loft_id="loft-c", distance=30000),
        arrival("t1", 1, "UA-26-0099", "2026-06-01T07:20:00Z"),
    ]
    assert speeds(events) == []


def test_exact_ring_wins_when_two_entries_share_a_chain():
    events = [
        race(
            entries=[
                {"ring": "A", "loft_id": "loft-a"},
                {"ring": "B", "loft_id": "loft-b"},
            ],
            distances={"loft-a": 60000, "loft-b": 45000},
        ),
        replaced("A", "B"),
        arrival("t1", 1, "A", "2026-06-01T08:00:00Z"),
    ]
    assert speeds(events) == [("A", Decimal("1000.00"))]


def test_rounding_half_up():
    raw = Decimal(751) * Decimal(60) / Decimal(12000)
    assert raw == Decimal("3.755")
    assert meters_per_minute(751, Decimal(12000)) == Decimal("3.76")


def test_tie_orders_by_entry_ring():
    events = [
        race(
            entries=[
                {"ring": "UA-26-0003", "loft_id": "loft-c"},
                {"ring": "UA-26-0002", "loft_id": "loft-b"},
            ],
            distances={"loft-b": 45000, "loft-c": 30000},
        ),
        arrival("t2", 1, "UA-26-0002", "2026-06-01T07:30:00Z"),
        arrival("t3", 1, "UA-26-0003", "2026-06-01T07:20:00Z"),
    ]
    assert speeds(events) == [
        ("UA-26-0002", Decimal("1500.00")),
        ("UA-26-0003", Decimal("1500.00")),
    ]


def test_races_are_isolated():
    events = power_cut_events() + [
        race(
            race_id="other",
            entries=[{"ring": "UA-26-0009", "loft_id": "loft-a"}],
            distances={"loft-a": 60000},
        ),
        arrival("t9", 1, "UA-26-0009", "2026-06-01T07:30:00Z", race_id="other"),
    ]
    assert speeds(events, "demo") == [
        ("UA-26-0002", Decimal("1500.00")),
        ("UA-26-0001", Decimal("1000.00")),
    ]
    assert speeds(events, "other") == [("UA-26-0009", Decimal("2000.00"))]
