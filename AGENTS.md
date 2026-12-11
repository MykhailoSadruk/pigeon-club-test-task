# For the agent

Write the model tests in `tests/test_scoring.py` and keep them green before any HTTP.

Do not change the protocol. `GET /races/{race_id}/results` stays a list of objects with `ring` and `speed_m_per_min`.

Calculate time and speed only through `Decimal` and `ROUND_HALF_UP`. Do not use the built-in `round`.

Do not put the task handoff file in the repository.
