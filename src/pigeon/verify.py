"""Post the check fixtures and compare race results."""

from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request
from decimal import Decimal, ROUND_HALF_UP
from typing import Any

QUANTUM = Decimal("0.01")


def load_fixture() -> tuple[list[dict[str, Any]], dict[str, list[dict[str, str]]]]:
    events = [
        {
            "type": "race",
            "race_id": "fixture-power-cut",
            "release_at": "2026-06-01T07:00:00Z",
            "entries": [
                {"ring": "UA-26-0001", "loft_id": "loft-a"},
                {"ring": "UA-26-0002", "loft_id": "loft-b"},
            ],
            "distances_m": {"loft-a": 60000, "loft-b": 45000},
        },
        {
            "type": "arrival",
            "timer_id": "fixture-pc-1",
            "seq": 1,
            "race_id": "fixture-power-cut",
            "ring": "UA-26-0001",
            "clock": "2026-06-01T08:00:00Z",
        },
        {
            "type": "power_on",
            "timer_id": "fixture-pc-2",
            "seq": 10,
            "clock": "1970-01-01T00:00:00Z",
        },
        {
            "type": "arrival",
            "timer_id": "fixture-pc-2",
            "seq": 11,
            "race_id": "fixture-power-cut",
            "ring": "UA-26-0002",
            "clock": "1970-01-01T00:30:00Z",
        },
        {
            "type": "clock_check",
            "timer_id": "fixture-pc-2",
            "seq": 12,
            "clock": "1970-01-01T01:00:00Z",
            "true_time": "2026-06-01T08:00:00Z",
        },
        {
            "type": "race",
            "race_id": "fixture-rounding",
            "release_at": "2026-06-01T07:00:00Z",
            "entries": [{"ring": "UA-26-0100", "loft_id": "loft-r"}],
            "distances_m": {"loft-r": 751},
        },
        {
            "type": "arrival",
            "timer_id": "fixture-round",
            "seq": 1,
            "race_id": "fixture-rounding",
            "ring": "UA-26-0100",
            "clock": "2026-06-01T10:20:00Z",
        },
        {
            "type": "race",
            "race_id": "fixture-ring",
            "release_at": "2026-06-01T07:00:00Z",
            "entries": [{"ring": "UA-26-0003", "loft_id": "loft-c"}],
            "distances_m": {"loft-c": 30000},
        },
        {
            "type": "arrival",
            "timer_id": "fixture-ring-t",
            "seq": 1,
            "race_id": "fixture-ring",
            "ring": "UA-26-0099",
            "clock": "2026-06-01T07:20:00Z",
        },
        {
            "type": "ring_replaced",
            "old_ring": "UA-26-0003",
            "new_ring": "UA-26-0099",
        },
    ]
    expected = {
        "fixture-power-cut": [
            {"ring": "UA-26-0002", "speed_m_per_min": "1500.00"},
            {"ring": "UA-26-0001", "speed_m_per_min": "1000.00"},
        ],
        "fixture-rounding": [
            {"ring": "UA-26-0100", "speed_m_per_min": "3.76"},
        ],
        "fixture-ring": [
            {"ring": "UA-26-0003", "speed_m_per_min": "1500.00"},
        ],
    }
    return events, expected


def post_all(base_url: str, events: list[dict[str, Any]]) -> None:
    for event in events:
        request = urllib.request.Request(
            f"{base_url}/events",
            data=json.dumps(event).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(request, timeout=5) as response:
            if response.status < 200 or response.status >= 300:
                raise urllib.error.HTTPError(
                    request.full_url,
                    response.status,
                    "event rejected",
                    response.headers,
                    None,
                )


def fetch_results(base_url: str, race_id: str) -> list[dict[str, Any]]:
    with urllib.request.urlopen(f"{base_url}/races/{race_id}/results", timeout=5) as response:
        return json.loads(response.read().decode("utf-8"))


def results_match(actual: list[dict[str, Any]], expected: list[dict[str, str]]) -> None:
    if len(actual) != len(expected):
        raise ValueError(f"expected {len(expected)} birds, got {len(actual)}")
    for got, want in zip(actual, expected):
        if got.get("ring") != want["ring"]:
            raise ValueError(f"expected ring {want['ring']}, got {got.get('ring')}")
        got_speed = Decimal(str(got["speed_m_per_min"])).quantize(QUANTUM, rounding=ROUND_HALF_UP)
        want_speed = Decimal(want["speed_m_per_min"]).quantize(QUANTUM, rounding=ROUND_HALF_UP)
        if got_speed != want_speed:
            raise ValueError(f"{want['ring']}: expected {want_speed}, got {got_speed}")


def main() -> int:
    base_url = os.environ.get("VERIFY_URL", "http://127.0.0.1:8000").rstrip("/")
    events, expected = load_fixture()
    read_only = "--read-only" in sys.argv[1:]
    try:
        if not read_only:
            post_all(base_url, events)
        for race_id, wanted in expected.items():
            results_match(fetch_results(base_url, race_id), wanted)
    except (urllib.error.URLError, ValueError, KeyError, json.JSONDecodeError) as exc:
        print(exc, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
