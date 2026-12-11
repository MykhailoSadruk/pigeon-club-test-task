# Decisions

| Choice | Reason |
| --- | --- |
| Python, FastAPI, Postgres | Events have to be stored and the time has to be exact. This is the stack used at work. |
| `Decimal` and `ROUND_HALF_UP` | Speed is meters per minute, to two places. Binary `float` and the built-in `round` use banker's rounding and miss a boundary such as 3.755. |
| Score when the result is read | An arrival can arrive before the race, and a ring change can arrive after the bird. A totals table would keep the old answer. |
| One `events` table, no foreign keys | The order events are sent is not their logical order. |
| Alembic | The schema is a revision. The API applies it on startup, so `docker compose up` is enough. |
| `DATABASE_URL` from the environment | The url is not hard-coded. `.env.sample` names the variable. Compose sets it for the local database. |
| No UI, auth, weather, or season ranking | The task asks for one closed dispute, not several unfinished ones. |

The dispute "who is faster" is closed by `GET /races/{race_id}/results`. The dispute "the loft is twisting the clock" is closed by the `clock_check` offset in [docs/assumptions.md](docs/assumptions.md).
