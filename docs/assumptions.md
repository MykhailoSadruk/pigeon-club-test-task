# Assumptions: clock, rings, idempotency

A race result is assembled from events at read time. There is no results table.

Speed is calculated only through `Decimal`, rounded with `ROUND_HALF_UP` to two places. The built-in `round` is not used.

## Timer clock

Time is recovered by `seq`, not by HTTP order. Within one `timer_id`, events are split into segments: segment 0 lasts until the first `power_on`, and each `power_on` opens the next one. A `clock_check` belongs to the segment its `seq` falls in. A gap in `seq` does not open a new segment and does not by itself mean the power went out.

Segment offset:

- Segment 0 with no check: offset `0`. `clock` is already UTC.
- Segment 0 with a check, and any later segment with a check: the offset comes from the check with the smallest `seq`, `true_time - clock`.
- A later segment with no check: the time is unknown. An arrival from that segment is not a finish.

Formula: `true_time = clock + (true_time - clock_check.clock)`. No epoch is hard-coded.

Several checks in one segment: the result uses the check with the smallest `seq`. If the offsets disagree by more than a second, that is a dispute mark. It does not change who is in the result. The race response does not include a list of suspicions. A separate `GET /timers/{timer_id}/clock` is outside this scope.

## Finish and speed

The finish is the earliest true arrival strictly after `release_at`, from every timer whose ring matches an entry. An arrival before release, an arrival exactly at release, a repeat arrival, a bird that is not in `entries`, and an arrival with unknown time are left out. Zero or negative flight time is not a finish.

Distance is `distances_m` for that entry's loft. `loft_id` is compared as a string. If the distance is missing, skip that bird and still score the rest of the race.

`meters_per_minute(distance_m, elapsed_seconds) = distance_m * 60 / elapsed_seconds`, `ROUND_HALF_UP` to `0.01`.

`score_race` takes events of every type and scores only the given `race_id`. The `race` event may sit in the list after the arrivals. Two `race` events with the same `race_id`: the first is used. Two entries with the same `ring`: the first is used. Two races in one list are not mixed.

A repeated `(timer_id, seq)` in `score_race` is one event. The first body in the list is kept.

An unknown `race_id` returns `200` and `[]`. Equal speeds are sorted by the entry ring, ascending.

## Rings

`ring` in the response is the number from `entries`. `ring_replaced` has no time and no `race_id`: it is one chain of numbers for the whole event list, applied at read time. A late replacement still links an arrival that is already stored. A forgotten replacement means the new ring does not match an entry, so the bird is absent. The chain `A→B→C` is one bird. Rings are not changed during the race itself.

If two entries fall on one chain, the arrival closes the entry whose ring matches literally. The other entry is not closed by that arrival.

`old_ring == new_ring` is `200` and an empty action.

## Idempotency

Repeating the same key with the same body returns `200` and `{"status":"duplicate"}`. The row is not duplicated. The first accept returns `200` and `{"status":"accepted"}`. The same key with a different body returns `409` and `{"status":"conflict"}`, and the first body stays in the database. Uniqueness is a Postgres constraint: the insert uses `ON CONFLICT (idempotency_key) DO NOTHING`, then the stored body is compared. The comparison is semantic: JSON field order and whitespace do not matter.

Keys:

- `arrival`, `power_on`, `clock_check` → `timer:{timer_id}:{seq}`
- `race` → `race:{race_id}`
- `ring_replaced` → `ring:{old_ring}->{new_ring}`

`seq` is already an integer, so `1` and `1.0` are one key.

Invalid JSON, an unknown `type`, a time without a timezone, a distance that is not a whole number of meters, or a `seq` that is not an integer returns `400`. `+00:00` is equivalent to `Z`. Fractional seconds are stored. A number that is whole in value (`60000.0`, `1.0`) is accepted as an integer. An extra field is ignored.

## Storage

One `events` table: `id bigserial`, `event_type text`, `payload jsonb`, `idempotency_key text unique`, `received_at timestamptz default now()`. `payload` holds the full event JSON, including `type`. There are no foreign keys between events: an arrival can arrive before `race`. The table is an Alembic revision applied when the API starts. `DATABASE_URL` comes from the environment.

The protocol has no weather. A season reliability ranking is not calculated.

## Numbers the tests check

Release in the examples below is `2026-06-01T07:00:00Z`, unless stated otherwise.

Power-cut example. `UA-26-0001`, `loft-a`, 60000 m, arrival `2026-06-01T08:00:00Z` with no `power_on` → 60 min → `1000.00`. `UA-26-0002`, `loft-b`, 45000 m: `power_on` seq 10 `clock = 1970-01-01T00:00:00Z`, arrival seq 11 `clock = 1970-01-01T00:30:00Z`, check seq 12 `clock = 1970-01-01T01:00:00Z`, `true_time = 2026-06-01T08:00:00Z`. The arrival's true time is `2026-06-01T07:30:00Z` → 30 min → `1500.00`. Order: `UA-26-0002` first, then `UA-26-0001`.

Rounding. 751 m and 12000 seconds are exactly `3.755`. `ROUND_HALF_UP` to two places gives `3.76`. The same case as a race: `UA-26-0100`, `loft-r`, 751 m, arrival `2026-06-01T10:20:00Z` → `3.76`.

A check on segment 0 overrides the zero offset. Check seq 1: `clock = 2026-06-01T06:00:00Z`, `true_time = 2026-06-01T06:00:02Z`. Arrival seq 2: `clock = 2026-06-01T08:00:00Z`. True time `2026-06-01T08:00:02Z`, 60000 m, 3602 seconds after release → `999.44`.

Second power cycle, 60000 m. Seq 1 `power_on` `1970-01-01T00:00:00Z`. Seq 2 check `clock = 1970-01-01T01:00:00Z`, `true_time = 2026-06-01T06:00:00Z`. Seq 3 arrival `clock = 1970-01-01T02:00:00Z` lands exactly on release `2026-06-01T07:00:00Z` and is not a finish. Seq 4 `power_on` `1970-01-01T00:00:00Z`. Seq 5 check `clock = 1970-01-01T00:30:00Z`, `true_time = 2026-06-01T08:00:00Z`. Seq 6 arrival `clock = 1970-01-01T00:30:00Z` → `2026-06-01T08:00:00Z` → `1000.00`.

A gap in `seq`: seq 1 and seq 5 with no `power_on` are both in segment 0. The finish is taken from the earlier true time.

Ring chain. Replacements `A→B` and `B→C`, entry `A`, arrival `C`, response `A`.

A tie. Two speeds of `1500.00`, rings `UA-26-0002` and `UA-26-0003`, in that order in the response.

Demo race `demo-season-1`. Entries: `UA-26-0001`/`loft-a`, `UA-26-0002`/`loft-b`, `UA-26-0003`/`loft-c`, `UA-26-0004`/`loft-a`. Distances: `loft-a` 60000, `loft-b` 45000, `loft-c` 30000. Expected order: `UA-26-0002` `1500.00`, `UA-26-0003` `1500.00`, `UA-26-0001` `1000.00`. `UA-26-0004` is absent: after `power_on` there was no check. `UA-26-0003` is in the response even though the timer saw `UA-26-0099`.

`fixture-power-cut` has the same order as the power-cut example: `UA-26-0002` `1500.00`, then `UA-26-0001` `1000.00`.

`fixture-ring`: entry `UA-26-0003` / `loft-c` / 30000 m, arrival of ring `UA-26-0099` at `2026-06-01T07:20:00Z`, replacement `UA-26-0003` → `UA-26-0099` sits in the list after the arrival. The response contains only `UA-26-0003` and `1500.00`.
