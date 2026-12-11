"""One model per event type. The HTTP route does not use these as its body."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, ValidationError, ValidationInfo, field_validator

from pigeon.scoring import as_int, parse_time


class _Event(BaseModel):
    model_config = ConfigDict(extra="allow")


class RaceEvent(_Event):
    type: Literal["race"]
    race_id: Any
    release_at: Any
    entries: Any
    distances_m: Any

    @field_validator("race_id", mode="before")
    @classmethod
    def _race_id(cls, value: Any) -> str:
        return _text(value, "race_id")

    @field_validator("release_at", mode="before")
    @classmethod
    def _release_at(cls, value: Any) -> Any:
        return _time(value, "release_at")

    @field_validator("entries", mode="before")
    @classmethod
    def _entries(cls, value: Any) -> list[dict[str, Any]]:
        if not isinstance(value, list):
            raise ValueError("entries must be a list")
        parsed: list[dict[str, Any]] = []
        for entry in value:
            if not isinstance(entry, dict):
                raise ValueError("entry must be an object")
            if not isinstance(entry.get("ring"), str) or not isinstance(entry.get("loft_id"), str):
                raise ValueError("ring and loft_id must be strings")
            parsed.append(dict(entry))
        return parsed

    @field_validator("distances_m", mode="before")
    @classmethod
    def _distances(cls, value: Any) -> dict[str, int]:
        if not isinstance(value, dict):
            raise ValueError("distances_m must be an object")
        parsed: dict[str, int] = {}
        for loft_id, meters in value.items():
            try:
                parsed[str(loft_id)] = as_int(meters)
            except (TypeError, ValueError) as exc:
                raise ValueError("distances_m must be whole meters") from exc
        return parsed


class _TimerEvent(_Event):
    timer_id: Any
    seq: Any
    clock: Any

    @field_validator("timer_id", mode="before")
    @classmethod
    def _timer_id(cls, value: Any) -> str:
        return _text(value, "timer_id")

    @field_validator("seq", mode="before")
    @classmethod
    def _seq(cls, value: Any) -> int:
        try:
            return as_int(value)
        except (TypeError, ValueError) as exc:
            raise ValueError("seq must be an integer") from exc

    @field_validator("clock", mode="before")
    @classmethod
    def _clock(cls, value: Any) -> Any:
        return _time(value, "clock")


class ArrivalEvent(_TimerEvent):
    type: Literal["arrival"]
    race_id: Any
    ring: Any

    @field_validator("race_id", "ring", mode="before")
    @classmethod
    def _strings(cls, value: Any, info: ValidationInfo) -> str:
        return _text(value, str(info.field_name))


class PowerOnEvent(_TimerEvent):
    type: Literal["power_on"]


class ClockCheckEvent(_TimerEvent):
    type: Literal["clock_check"]
    true_time: Any

    @field_validator("true_time", mode="before")
    @classmethod
    def _true_time(cls, value: Any) -> Any:
        return _time(value, "true_time")


class RingReplacedEvent(_Event):
    type: Literal["ring_replaced"]
    old_ring: Any
    new_ring: Any

    @field_validator("old_ring", "new_ring", mode="before")
    @classmethod
    def _rings(cls, value: Any, info: ValidationInfo) -> str:
        return _text(value, str(info.field_name))


MODELS: dict[str, type[_Event]] = {
    "race": RaceEvent,
    "arrival": ArrivalEvent,
    "power_on": PowerOnEvent,
    "clock_check": ClockCheckEvent,
    "ring_replaced": RingReplacedEvent,
}


def parse_event(body: Any) -> dict[str, Any]:
    """Validate one event and return the body to store. Extra fields stay."""
    if not isinstance(body, dict):
        raise ValueError("event must be a JSON object")
    event_type = body.get("type")
    model = MODELS.get(event_type) if isinstance(event_type, str) else None
    if model is None:
        raise ValueError("unknown type")
    try:
        parsed = model.model_validate(body)
    except ValidationError as exc:
        raise _as_value_error(exc) from exc
    return parsed.model_dump()


def _text(value: Any, field_name: str) -> str:
    if not isinstance(value, str):
        raise ValueError(f"{field_name} must be a string")
    return value


def _time(value: Any, field_name: str) -> Any:
    try:
        parse_time(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{field_name} must be a time with a timezone") from exc
    return value


def _as_value_error(exc: ValidationError) -> ValueError:
    errors = exc.errors()
    missing = [
        str(err["loc"][0])
        for err in errors
        if err["type"] == "missing" and err.get("loc") and isinstance(err["loc"][0], str)
    ]
    if missing:
        return ValueError(f"missing {', '.join(missing)}")
    cause = errors[0].get("ctx", {}).get("error")
    if isinstance(cause, ValueError) and cause.args:
        return ValueError(str(cause))
    return ValueError(errors[0]["msg"])
