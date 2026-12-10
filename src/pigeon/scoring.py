"""Score one race from raw timer events."""

from __future__ import annotations

from datetime import datetime, timedelta
from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Iterable, Mapping

TIMER_EVENT_TYPES = frozenset({"arrival", "power_on", "clock_check"})


def meters_per_minute(distance_m: int, elapsed_seconds: Decimal) -> Decimal:
    """Meters per minute, half-up to two places. Non-positive time is not a finish."""
    distance = Decimal(as_int(distance_m))
    elapsed = (
        elapsed_seconds
        if isinstance(elapsed_seconds, Decimal)
        else Decimal(str(elapsed_seconds))
    )
    if elapsed <= 0:
        raise ValueError("elapsed time is not a finish")
    speed = distance * Decimal(60) / elapsed
    return speed.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def offset_for_seq(timer_events: Iterable[Mapping[str, Any]], seq: int) -> timedelta | None:
    """Clock offset for one timer seq. None means the segment has no true time."""
    events = _dedupe_by_seq(timer_events)
    assigned = _assign_segments(events)
    target = as_int(seq)
    segment = _segment_for_seq(assigned, target)
    checks = [
        event
        for event_segment, event in assigned
        if event_segment == segment and event.get("type") == "clock_check"
    ]
    if not checks:
        if segment == 0:
            return timedelta(0)
        return None
    check = min(checks, key=lambda event: as_int(event["seq"]))
    return parse_time(check["true_time"]) - parse_time(check["clock"])


def resolve_ring(
    arrival_ring: str,
    entries: Iterable[Mapping[str, Any]],
    replacements: Iterable[Mapping[str, Any]],
) -> str | None:
    """Entry ring for an arrival, or None when the bird was not entered."""
    parent: dict[str, str] = {}

    def find(ring: str) -> str:
        parent.setdefault(ring, ring)
        while parent[ring] != ring:
            parent[ring] = parent[parent[ring]]
            ring = parent[ring]
        return ring

    def union(left: str, right: str) -> None:
        left_root = find(left)
        right_root = find(right)
        if left_root != right_root:
            parent[right_root] = left_root

    for replacement in replacements:
        old_ring = replacement.get("old_ring")
        new_ring = replacement.get("new_ring")
        if not isinstance(old_ring, str) or not isinstance(new_ring, str):
            continue
        if old_ring == new_ring:
            continue
        union(old_ring, new_ring)

    entry_rings: list[str] = []
    seen: set[str] = set()
    for entry in entries:
        ring = entry.get("ring")
        if not isinstance(ring, str) or ring in seen:
            continue
        seen.add(ring)
        entry_rings.append(ring)

    arrival_root = find(arrival_ring)
    candidates = [ring for ring in entry_rings if find(ring) == arrival_root]
    for ring in candidates:
        if ring == arrival_ring:
            return ring
    if len(candidates) == 1:
        return candidates[0]
    return None


def score_race(events: Iterable[Mapping[str, Any]], race_id: str) -> list[dict[str, Any]]:
    """Birds from this race that have a known finish, fastest first."""
    event_list = list(events)
    race = _first_race(event_list, race_id)
    if race is None:
        return []

    release_at = parse_time(race["release_at"])
    entries = list(race.get("entries") or [])
    distances = {
        str(loft_id): meters
        for loft_id, meters in dict(race.get("distances_m") or {}).items()
    }
    replacements = _replacements(event_list)
    by_timer = _timer_events(event_list)

    finishes: dict[str, datetime] = {}
    for timer_id, timer_events in by_timer.items():
        for event in timer_events:
            if event.get("type") != "arrival" or event.get("race_id") != race_id:
                continue
            arrival_ring = event.get("ring")
            if not isinstance(arrival_ring, str):
                continue
            resolved = resolve_ring(arrival_ring, entries, replacements)
            if resolved is None:
                continue
            offset = offset_for_seq(timer_events, event["seq"])
            if offset is None:
                continue
            true_time = parse_time(event["clock"]) + offset
            if true_time <= release_at:
                continue
            current = finishes.get(resolved)
            if current is None or true_time < current:
                finishes[resolved] = true_time

    results: list[dict[str, Any]] = []
    seen_rings: set[str] = set()
    for entry in entries:
        ring = entry.get("ring")
        loft_id = entry.get("loft_id")
        if not isinstance(ring, str) or ring in seen_rings:
            continue
        seen_rings.add(ring)
        finish = finishes.get(ring)
        if finish is None or not isinstance(loft_id, str):
            continue
        if loft_id not in distances:
            continue
        elapsed = seconds_between(finish, release_at)
        if elapsed <= 0:
            continue
        results.append(
            {
                "ring": ring,
                "speed_m_per_min": meters_per_minute(distances[loft_id], elapsed),
            }
        )

    results.sort(key=lambda row: (-row["speed_m_per_min"], row["ring"]))
    return results


def parse_time(value: datetime | str) -> datetime:
    if isinstance(value, datetime):
        parsed = value
    elif isinstance(value, str):
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    else:
        raise ValueError("time must be an ISO 8601 string or datetime")
    if parsed.tzinfo is None or parsed.tzinfo.utcoffset(parsed) is None:
        raise ValueError("time requires a timezone")
    return parsed


def seconds_between(later: datetime, earlier: datetime) -> Decimal:
    delta = later - earlier
    return (
        Decimal(delta.days) * Decimal(86400)
        + Decimal(delta.seconds)
        + Decimal(delta.microseconds) / Decimal(1_000_000)
    )


def as_int(value: Any) -> int:
    if isinstance(value, bool):
        raise ValueError("expected an integer")
    if isinstance(value, int):
        return value
    if isinstance(value, (float, Decimal)):
        number = Decimal(str(value))
        if number != number.to_integral_value():
            raise ValueError("expected an integer")
        return int(number)
    raise ValueError("expected an integer")


def _dedupe_by_seq(timer_events: Iterable[Mapping[str, Any]]) -> list[Mapping[str, Any]]:
    seen: set[int] = set()
    kept: list[Mapping[str, Any]] = []
    for event in timer_events:
        seq = as_int(event["seq"])
        if seq in seen:
            continue
        seen.add(seq)
        kept.append(event)
    return kept


def _assign_segments(
    events: Iterable[Mapping[str, Any]],
) -> list[tuple[int, Mapping[str, Any]]]:
    segment = 0
    assigned: list[tuple[int, Mapping[str, Any]]] = []
    for event in sorted(events, key=lambda item: as_int(item["seq"])):
        if event.get("type") == "power_on":
            segment += 1
        assigned.append((segment, event))
    return assigned


def _segment_for_seq(
    assigned: list[tuple[int, Mapping[str, Any]]],
    target: int,
) -> int:
    segment = 0
    for event_segment, event in assigned:
        if as_int(event["seq"]) <= target:
            segment = event_segment
        else:
            break
    return segment


def _first_race(events: Iterable[Mapping[str, Any]], race_id: str) -> Mapping[str, Any] | None:
    for event in events:
        if event.get("type") == "race" and event.get("race_id") == race_id:
            return event
    return None


def _replacements(events: Iterable[Mapping[str, Any]]) -> list[dict[str, str]]:
    seen: set[tuple[str, str]] = set()
    replacements: list[dict[str, str]] = []
    for event in events:
        if event.get("type") != "ring_replaced":
            continue
        old_ring = event.get("old_ring")
        new_ring = event.get("new_ring")
        if not isinstance(old_ring, str) or not isinstance(new_ring, str):
            continue
        pair = (old_ring, new_ring)
        if pair in seen:
            continue
        seen.add(pair)
        replacements.append({"old_ring": old_ring, "new_ring": new_ring})
    return replacements


def _timer_events(events: Iterable[Mapping[str, Any]]) -> dict[str, list[Mapping[str, Any]]]:
    seen: set[tuple[str, int]] = set()
    grouped: dict[str, list[Mapping[str, Any]]] = {}
    for event in events:
        if event.get("type") not in TIMER_EVENT_TYPES:
            continue
        timer_id = event.get("timer_id")
        if not isinstance(timer_id, str):
            continue
        seq = as_int(event["seq"])
        key = (timer_id, seq)
        if key in seen:
            continue
        seen.add(key)
        grouped.setdefault(timer_id, []).append(event)
    return grouped
