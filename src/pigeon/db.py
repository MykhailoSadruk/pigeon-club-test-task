"""Store events in Postgres and read them back for scoring."""

from __future__ import annotations

import json
import os
import time
from decimal import Decimal
from pathlib import Path
from typing import Any

import psycopg
from psycopg import errors
from psycopg.types.json import Json

from pigeon.scoring import as_int, parse_time, score_race

SCHEMA_PATH = Path(__file__).with_name("schema.sql")
DEFAULT_DATABASE_URL = "postgresql://pigeon:pigeon@localhost:5432/pigeon"
TIMER_TYPES = frozenset({"arrival", "power_on", "clock_check"})


def database_url() -> str:
    return os.environ.get("DATABASE_URL", DEFAULT_DATABASE_URL)


def connect() -> psycopg.Connection:
    return psycopg.connect(database_url())


def connect_with_retry(attempts: int = 10, pause_seconds: float = 0.5) -> psycopg.Connection:
    last_error: Exception | None = None
    for _ in range(attempts):
        try:
            return connect()
        except psycopg.Error as exc:
            last_error = exc
            time.sleep(pause_seconds)
    assert last_error is not None
    raise last_error


def apply_schema(conn: psycopg.Connection) -> None:
    conn.execute(SCHEMA_PATH.read_text(encoding="utf-8"))
    conn.commit()


def parse_event(body: Any) -> dict[str, Any]:
    if not isinstance(body, dict):
        raise ValueError("event must be a JSON object")
    event = dict(body)
    event_type = event.get("type")
    if not isinstance(event_type, str) or event_type not in {
        "race",
        "arrival",
        "power_on",
        "clock_check",
        "ring_replaced",
    }:
        raise ValueError("unknown type")
    if event_type == "race":
        _require(event, "race_id", "release_at", "entries", "distances_m")
        _require_str(event, "race_id")
        _require_time(event, "release_at")
        event["entries"] = _parse_entries(event["entries"])
        event["distances_m"] = _parse_distances(event["distances_m"])
    elif event_type == "arrival":
        _require(event, "timer_id", "seq", "race_id", "ring", "clock")
        _require_str(event, "timer_id", "race_id", "ring")
        event["seq"] = _require_int(event, "seq")
        _require_time(event, "clock")
    elif event_type == "power_on":
        _require(event, "timer_id", "seq", "clock")
        _require_str(event, "timer_id")
        event["seq"] = _require_int(event, "seq")
        _require_time(event, "clock")
    elif event_type == "clock_check":
        _require(event, "timer_id", "seq", "clock", "true_time")
        _require_str(event, "timer_id")
        event["seq"] = _require_int(event, "seq")
        _require_time(event, "clock")
        _require_time(event, "true_time")
    else:
        _require(event, "old_ring", "new_ring")
        _require_str(event, "old_ring", "new_ring")
    return event


def event_key(event: dict[str, Any]) -> str:
    event_type = event["type"]
    if event_type in TIMER_TYPES:
        return f"timer:{event['timer_id']}:{as_int(event['seq'])}"
    if event_type == "race":
        return f"race:{event['race_id']}"
    if event_type == "ring_replaced":
        return f"ring:{event['old_ring']}->{event['new_ring']}"
    raise ValueError("unknown type")


def load_events(conn: psycopg.Connection) -> list[dict[str, Any]]:
    rows = conn.execute("select payload from events order by id").fetchall()
    return [row[0] for row in rows]


def same_payload(left: Any, right: Any) -> bool:
    """Compare event bodies by value. Key order and surrounding whitespace do not count."""
    return _canonical(left) == _canonical(right)


def save_event(conn: psycopg.Connection, event: dict[str, Any]) -> str:
    """Insert one event. Same body returns duplicate; a different body returns conflict."""
    key = event_key(event)
    try:
        with conn.transaction():
            conn.execute(
                """
                insert into events (event_type, payload, idempotency_key)
                values (%s, %s, %s)
                """,
                (event["type"], Json(event), key),
            )
    except errors.UniqueViolation:
        row = conn.execute(
            "select payload from events where idempotency_key = %s",
            (key,),
        ).fetchone()
        if row is not None and same_payload(row[0], event):
            return "duplicate"
        return "conflict"
    return "accepted"


def _canonical(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(key): _canonical(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_canonical(item) for item in value]
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float, Decimal)):
        number = Decimal(str(value))
        if number == number.to_integral_value():
            return int(number)
        return number
    return value


def results_for(conn: psycopg.Connection, race_id: str) -> list[dict[str, Any]]:
    scored = score_race(load_events(conn), race_id)
    return [
        {"ring": row["ring"], "speed_m_per_min": _json_number(row["speed_m_per_min"])}
        for row in scored
    ]


def _json_number(value: Decimal) -> float:
    return json.loads(format(value, "f"))


def _require(event: dict[str, Any], *fields: str) -> None:
    missing = [field for field in fields if field not in event]
    if missing:
        raise ValueError(f"missing {', '.join(missing)}")


def _require_str(event: dict[str, Any], *fields: str) -> None:
    for field in fields:
        if not isinstance(event[field], str):
            raise ValueError(f"{field} must be a string")


def _require_time(event: dict[str, Any], field: str) -> None:
    try:
        parse_time(event[field])
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{field} must be a time with a timezone") from exc


def _require_int(event: dict[str, Any], field: str) -> int:
    try:
        return as_int(event[field])
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{field} must be an integer") from exc


def _parse_entries(entries: Any) -> list[dict[str, Any]]:
    if not isinstance(entries, list):
        raise ValueError("entries must be a list")
    parsed: list[dict[str, Any]] = []
    for entry in entries:
        if not isinstance(entry, dict):
            raise ValueError("entry must be an object")
        if not isinstance(entry.get("ring"), str) or not isinstance(entry.get("loft_id"), str):
            raise ValueError("ring and loft_id must be strings")
        parsed.append(dict(entry))
    return parsed


def _parse_distances(distances: Any) -> dict[str, int]:
    if not isinstance(distances, dict):
        raise ValueError("distances_m must be an object")
    parsed: dict[str, int] = {}
    for loft_id, meters in distances.items():
        try:
            parsed[str(loft_id)] = as_int(meters)
        except (TypeError, ValueError) as exc:
            raise ValueError("distances_m must be whole meters") from exc
    return parsed
