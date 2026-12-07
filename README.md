# Sensor API

Small FastAPI service that stores sensor readings in memory and shows them on a
self-refreshing HTML dashboard. Built for CCE395 makeup classwork against
[`SPEC.md`](SPEC.md) (requirements R1–R5, acceptance criteria A1–A8).

## Run

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
python -m pip install fastapi uvicorn httpx pytest
uvicorn sensor_api.main:app --reload
```

- Dashboard: http://127.0.0.1:8000
- Interactive API docs: http://127.0.0.1:8000/docs

## Test

```bash
python -m pytest -q
```

Eight tests, one per acceptance criterion (`test_A1_…` … `test_A8_…`).

## Endpoints

| Method | Path | Purpose |
|---|---|---|
| POST | `/readings` | Store `{sensor_id, value, unit}`, returns 201 with an id |
| GET | `/readings` | All readings, or `?sensor_id=X` to filter |
| GET | `/stats/{sensor_id}` | count, min, max, mean (2 dp); 404 if unknown |
| GET | `/` | HTML dashboard, last 10 readings, newest first |

Validation (R2): `sensor_id` 1–20 chars, `value` −1000…1000, `unit` one of
`C`, `%`, `V`. Anything else returns 422.

## Security

See [`RISKS.md`](RISKS.md). Reviewed with the project's own `reviewer` subagent
(`.claude/agents/reviewer.md`).
