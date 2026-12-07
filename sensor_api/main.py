"""Sensor API - implements R1-R5 of SPEC.md."""

from __future__ import annotations

import html
from itertools import count
from typing import Literal, Optional

from fastapi import FastAPI, HTTPException, Path, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel, Field

app = FastAPI(title="Sensor API", version="1.0.0")

# R2: allowed units.
Unit = Literal["C", "%", "V"]

# Bounds on identifiers, applied to the body, the query and the path alike.
ID_MIN, ID_MAX = 1, 20

# Security fix (reviewer finding 4): the in-memory store is capped so that an
# unauthenticated client cannot grow it until the process runs out of memory.
MAX_READINGS = 10_000


class ReadingIn(BaseModel):
    """Body of POST /readings. Pydantic rejects anything else with 422 (R2)."""

    sensor_id: str = Field(min_length=ID_MIN, max_length=ID_MAX)
    # allow_inf_nan=False (reviewer finding 1): without it, NaN / Infinity slip
    # past ge/le and blow up the error renderer with a 500 instead of a 422.
    value: float = Field(ge=-1000, le=1000, allow_inf_nan=False)
    unit: Unit


class Reading(ReadingIn):
    id: int


# In-memory store (R1).
_readings: list[Reading] = []
_ids = count(1)


def reset_store() -> None:
    """Empty the store and restart ids at 1. Used by the tests."""
    global _ids
    _readings.clear()
    _ids = count(1)


@app.exception_handler(RequestValidationError)
def validation_error_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    """Return 422 for every invalid body (R2).

    FastAPI's default handler echoes the offending value back under "input".
    When that value is NaN or Infinity, json.dumps(allow_nan=False) raises
    inside the handler and the client gets a 500. Dropping "input" keeps the
    response renderable and avoids reflecting attacker-controlled data.
    """
    safe = [{k: v for k, v in err.items() if k != "input"} for err in exc.errors()]
    return JSONResponse(status_code=422, content={"detail": safe})


@app.post("/readings", status_code=201, response_model=Reading)
def create_reading(reading: ReadingIn) -> Reading:
    """R1: store a reading and return it with an id."""
    stored = Reading(id=next(_ids), **reading.model_dump())
    _readings.append(stored)
    if len(_readings) > MAX_READINGS:  # drop the oldest, keep memory bounded
        del _readings[: len(_readings) - MAX_READINGS]
    return stored


@app.get("/readings", response_model=list[Reading])
def list_readings(
    sensor_id: Optional[str] = Query(default=None, min_length=ID_MIN, max_length=ID_MAX),
    limit: int = Query(default=1000, ge=1, le=MAX_READINGS),
    offset: int = Query(default=0, ge=0),
) -> list[Reading]:
    """R3: all readings, or only those of one sensor.

    limit/offset (reviewer finding 5) keep one response from growing without
    bound as the store fills up.
    """
    if sensor_id is None:
        selected = list(_readings)
    else:
        selected = [r for r in _readings if r.sensor_id == sensor_id]
    return selected[offset : offset + limit]


@app.get("/stats/{sensor_id}")
def stats(
    sensor_id: str = Path(min_length=ID_MIN, max_length=ID_MAX),
) -> dict:
    """R4: count, min, max and mean (2 decimals) for one sensor."""
    values = [r.value for r in _readings if r.sensor_id == sensor_id]
    if not values:
        # Constant message (reviewer finding 3): never reflect the caller's
        # own text back in the error body.
        raise HTTPException(status_code=404, detail="Unknown sensor")
    return {
        "sensor_id": sensor_id,
        "count": len(values),
        "min": min(values),
        "max": max(values),
        "mean": round(sum(values) / len(values), 2),
    }


@app.get("/", response_class=HTMLResponse)
def dashboard() -> HTMLResponse:
    """R5: the last 10 readings, newest first, refreshing every 5 s."""
    latest = list(reversed(_readings[-10:]))

    if latest:
        rows = "\n".join(
            "<tr><td>{id}</td><td>{sensor}</td><td>{value}</td><td>{unit}</td></tr>".format(
                id=r.id,
                # R5/A8: user text is escaped, so it is shown as text, never as HTML.
                sensor=html.escape(r.sensor_id),
                value=html.escape(str(r.value)),
                unit=html.escape(r.unit),
            )
            for r in latest
        )
    else:
        rows = '<tr><td colspan="4" class="empty">No readings yet.</td></tr>'

    page = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta http-equiv="refresh" content="5">
<title>Sensor Dashboard</title>
<style>
  body {{ font-family: system-ui, sans-serif; margin: 2rem; background: #f6f7f9; color: #1a1a1a; }}
  h1 {{ font-size: 1.4rem; }}
  p.sub {{ color: #666; font-size: .9rem; }}
  table {{ border-collapse: collapse; width: 100%; max-width: 640px; background: #fff; }}
  th, td {{ border: 1px solid #ddd; padding: .5rem .75rem; text-align: left; }}
  th {{ background: #eceff3; }}
  td.empty {{ color: #888; text-align: center; }}
</style>
</head>
<body>
<h1>Sensor Dashboard</h1>
<p class="sub">Last 10 readings, newest first. Refreshes every 5 seconds.</p>
<table>
<thead><tr><th>ID</th><th>Sensor</th><th>Value</th><th>Unit</th></tr></thead>
<tbody>
{rows}
</tbody>
</table>
</body>
</html>"""
    return HTMLResponse(content=page)
