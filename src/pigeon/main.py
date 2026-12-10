"""HTTP API for loft timer events."""

from __future__ import annotations

import json
from contextlib import asynccontextmanager

import psycopg
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse

from pigeon.db import apply_schema, connect, connect_with_retry, parse_event, results_for, save_event


@asynccontextmanager
async def lifespan(_app: FastAPI):
    connection = connect_with_retry()
    try:
        apply_schema(connection)
    finally:
        connection.close()
    yield


app = FastAPI(title="Pigeon club", lifespan=lifespan)


@app.get("/health")
def health() -> dict[str, str]:
    try:
        with connect() as connection:
            row = connection.execute("select 1").fetchone()
    except psycopg.Error as exc:
        raise HTTPException(status_code=503, detail="database unavailable") from exc
    if row is None or row[0] != 1:
        raise HTTPException(status_code=503, detail="database unavailable")
    return {"status": "ok"}


@app.post("/events")
async def post_event(request: Request) -> JSONResponse:
    try:
        body = json.loads(await request.body() or b"null")
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=400, detail="invalid json") from exc
    try:
        event = parse_event(body)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    with connect() as connection:
        status = save_event(connection, event)
    code = 409 if status == "conflict" else 200
    return JSONResponse(status_code=code, content={"status": status})


@app.get("/races/{race_id}/results")
def race_results(race_id: str) -> list[dict[str, object]]:
    with connect() as connection:
        return results_for(connection, race_id)
