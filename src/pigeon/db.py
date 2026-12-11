"""Store events in Postgres and read them back for scoring."""

from __future__ import annotations

import json
import os
import time
from datetime import timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

import psycopg
from psycopg.types.json import Json

from pigeon.models import parse_event
from pigeon.scoring import as_int, parse_time, score_race

TIMER_TYPES = frozenset({"arrival", "power_on", "clock_check"})


def database_url() -> str:
    url = os.environ.get("DATABASE_URL")
    if not url:
        raise RuntimeError("DATABASE_URL is not set")
    return url


def connect() -> psycopg.Connection:
    return psycopg.connect(database_url())


def upgrade_schema(attempts: int = 10, pause_seconds: float = 0.5) -> None:
    """Apply Alembic revisions. Retries while Postgres is still starting."""
    from alembic import command
    from alembic.config import Config

    url = database_url()
    if url.startswith("postgresql://"):
        url = "postgresql+psycopg://" + url.removeprefix("postgresql://")
    root = Path.cwd()
    last_error: Exception | None = None
    for _ in range(attempts):
        try:
            cfg = Config(str(root / "alembic.ini"))
            cfg.set_main_option("script_location", str(root / "alembic"))
            cfg.set_main_option("sqlalchemy.url", url)
            command.upgrade(cfg, "head")
            return
        except Exception as exc:
            last_error = exc
            time.sleep(pause_seconds)
    assert last_error is not None
    raise last_error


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
    """Compare parsed JSON values. Key order does not count, 1 and 1.0 match, and Z and +00:00 are one instant.

    Whitespace is already gone: the JSON parser removes it before this runs.
    """
    return _canonical(left) == _canonical(right)


def save_event(conn: psycopg.Connection, event: dict[str, Any]) -> str:
    """Insert one event. The unique key is enforced by Postgres, not by a prior read."""
    key = event_key(event)
    with conn.transaction():
        inserted = conn.execute(
            """
            insert into events (event_type, payload, idempotency_key)
            values (%s, %s, %s)
            on conflict (idempotency_key) do nothing
            returning id
            """,
            (event["type"], Json(event), key),
        ).fetchone()
        if inserted is not None:
            return "accepted"
        row = conn.execute(
            "select payload from events where idempotency_key = %s",
            (key,),
        ).fetchone()
    if row is not None and same_payload(row[0], event):
        return "duplicate"
    return "conflict"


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
    if isinstance(value, str):
        instant = _canonical_instant(value)
        if instant is not None:
            return instant
    return value


def _canonical_instant(value: str) -> str | None:
    """UTC instant for comparison. The stored body keeps the original spelling."""
    if "T" not in value:
        return None
    try:
        parsed = parse_time(value)
    except (TypeError, ValueError):
        return None
    utc = parsed.astimezone(timezone.utc).replace(tzinfo=None)
    return utc.isoformat(timespec="microseconds")


def results_for(conn: psycopg.Connection, race_id: str) -> list[dict[str, Any]]:
    scored = score_race(load_events(conn), race_id)
    return [
        {"ring": row["ring"], "speed_m_per_min": _json_number(row["speed_m_per_min"])}
        for row in scored
    ]


def _json_number(value: Decimal) -> float:
    return json.loads(format(value, "f"))
