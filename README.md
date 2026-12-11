# Homing pigeon club

The application works out which bird flew faster. The club sends the race conditions, and the timers send the arrivals. Speed is the distance to the loft divided by the minutes from release to the first arrival after release.

There is no interface. Docker is enough to run and check the project.

## Run

From the repository root:

    docker compose up -d --wait

- API: http://localhost:8000
- Health: http://localhost:8000/health
- Request reference: http://localhost:8000/docs

The simulator sends the `demo-season-1` race by itself and then stays running. That way `docker compose up --wait` waits for the healthy services and does not treat the simulator finishing as a failure. A later `docker compose up` after `down` sends the same events. The result does not change.

Demo result:

    curl -s http://localhost:8000/races/demo-season-1/results

Expected order: `UA-26-0002` at 1500, `UA-26-0003` at 1500, `UA-26-0001` at 1000. `UA-26-0004` is absent: after the clock reset the judge never checked the time, so the finish is unknown.

## Check

    docker compose exec -T app python -m pytest -q
    docker compose exec -T app python -m pigeon.verify
    scripts/check-persistence.sh

`pytest` checks the calculation and does not touch the database. `verify` sends three races of its own to the API that is already up and compares the numbers. The command can be run again. `check-persistence.sh` runs verify, then `docker compose down` without `-v`, brings the stack back up, and reads the same races without posting them again. The data lives in the `pgdata` volume.

Send your own events on any other `race_id`. The demo and the check already use `demo-season-1`, `fixture-power-cut`, `fixture-rounding`, and `fixture-ring`.

## Protocol

`POST /events` accepts one JSON event per request. A `2xx` response means the event was accepted.

`GET /races/{race_id}/results` returns

    [{"ring": "UA-26-0001", "speed_m_per_min": 1234.56}]

The array contains only birds from `entries` that have a known finish, fastest first. `ring` is the number from the race entry. An unknown race, or a race with no finishes, returns `200` and `[]`.

Event types: `race` (the club, before the start), `arrival`, `power_on`, `clock_check` (the timer), `ring_replaced` (the owner). The fields are the ones in the task. Invalid JSON, an unknown type, a time without a timezone, or a distance that is not a whole number of meters returns `400`.

## How a result is calculated

Events can arrive in any order and can be repeated after a timeout. Each `GET` builds the answer from every stored event. There is no totals table, so an event that arrives later than its logical time corrects the next read.

One timer is ordered by `seq`, not by HTTP order. The pair `timer_id` and `seq` is unique for `arrival`, `power_on`, and `clock_check`. A repeat with the same body returns `200` and does not add a row. The same key with a different body returns `409`, and the first body stays in the database. The race key is `race_id`. The ring-replacement key is the pair of the old and new numbers. Bodies are compared by value, not by field order.

Until the first `power_on`, the clock already shows UTC. If that segment has a `clock_check`, the offset comes from it. Each later `power_on` opens a new segment with a reset clock. True time there is known only from that segment's check: `true = clock + (true_time - check clock)`. The check with the smallest `seq` is used. With no check, the arrival is not a finish. A gap in `seq` does not by itself mean the power went out. If several checks in one segment disagree by more than a second, the speed is still taken from the first. A list of suspicions is not added to the race response.

A bird's finish is the earliest true arrival strictly after `release_at`, from every timer whose ring matches an entry. An arrival before release, an arrival exactly at release, a repeat arrival, and a bird that was not entered are left out. Distance is the loft's meters from `distances_m`. Speed is meters per minute. The calculation uses `Decimal`, half up to two places: 751 meters in 12000 seconds is 3.76. Equal speeds are then sorted by the entry ring, ascending.

A ring replacement has no time. It is one bird's chain of numbers for the whole season, applied when the result is read. A replacement the owner sent after the arrival still links the rings. If the replacement was forgotten, the new ring does not match an entry and the bird is absent. Rings are not changed during the race itself. If `entries` contains both the old and the new ring, the arrival closes the entry whose number matches literally.

## Decisions

Python, FastAPI, and Postgres. The task turns on time and rounding, so speed uses `Decimal` with `ROUND_HALF_UP`, rather than binary `float` or the built-in `round`. The images `python:3.12-slim` and `postgres:16-alpine` are official and have no `--platform`: on amd64 and on arm64, compose builds the image for the machine it is running on. There are no cloud accounts and no keys. The database password is written in `docker-compose.yml` and is only for the local Postgres.

Events sit in one table. An arrival can come in before the race description, and a foreign key would only get in the way. A UI, authentication, weather, and a season reliability ranking are left out on purpose: the task prefers one closed dispute to several unfinished ones. The dispute "who is faster" is closed by the results protocol. The dispute "the loft is twisting the clock" is closed by the check rule above.

## In half an hour

Clone the repository into an empty directory, start compose, and run the three commands in Check. That is enough to see the startup, the tests, and that the data is kept. Why the rules are these ones: this file, `docs/decisions.md`, and `docs/assumptions.md`. The calculation itself: `src/pigeon/scoring.py` and `tests/test_scoring.py`. How the agent worked with this: `AGENTS.md`. The commit history was not squashed: first the model and the tests, then the API, then compose.

## What is missing

There is no separate report for a timer whose checks in one segment disagree by more than a second. That does not change the result list: speed is still taken from the check with the smallest `seq`.
