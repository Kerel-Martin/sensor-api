# RISKS

Findings from the project's own `reviewer` subagent (`.claude/agents/reviewer.md`),
run over the whole project before committing. Each risk below was reproduced
against the running server, then fixed and re-verified.

| Risk | What could go wrong | How I fixed it (or would fix it) |
|---|---|---|
| **Non-finite numbers crash the validator** (`sensor_api/main.py`, `value` field). `Field(ge=-1000, le=1000)` leaves Pydantic's `allow_inf_nan` at its default `True`, so `NaN` / `Infinity` reach FastAPI's error renderer, which calls `json.dumps(..., allow_nan=False)` and raises *inside* the error handler. | SPEC R2 says bad input returns 422, but the server actually returned **500**. Verified: `POST {"value": NaN}` → 500. Every such request burns an unhandled traceback, and an attacker gets a cheap, repeatable way to generate server errors and noisy logs. | **Fixed.** Set `allow_inf_nan=False` on the `value` field and added a `RequestValidationError` handler that strips the echoed `"input"` key before rendering. Re-verified: `NaN`, `Infinity` and `5000` all now return **422**; a valid POST still returns 201. |
| **The reading store grows without limit** (`_readings` list, appended in `create_reading`). No cap, no eviction, no retention policy — and no authentication on `POST /readings`. | Any anonymous client can POST in a loop until the process runs out of memory and the API dies for everyone. The reviewer confirmed 5,000 unauthenticated POSTs were all retained. `GET /readings` then amplified this: one request serialized a 258 KB response, growing linearly. | **Fixed.** Capped the store at `MAX_READINGS = 10_000`, dropping the oldest readings past the cap, and added `limit` (default 1000, max 10 000) and `offset` query parameters to `GET /readings` so one response can no longer grow without bound. **Would also fix:** per-client rate limiting on `POST /readings`, which the current in-memory design cannot provide. |
| **Attacker-controlled text reflected in errors, and unvalidated identifiers** (`GET /stats/{sensor_id}`, `GET /readings?sensor_id=`). The path parameter had no length limit and was interpolated straight into the 404 body (`f"Unknown sensor: {sensor_id}"`); the query parameter carried none of the 1–20 character bounds the request body has. | Verified: `GET /stats/<img src=x onerror=alert(1)>` echoed the payload back verbatim, and a 2 000-character query string was accepted with a 200. Not XSS today because the response is JSON, but it becomes XSS the moment that message is rendered in a page or an error console, and it is a log-injection vector right now. | **Fixed.** `sensor_id` now uses `Path(min_length=1, max_length=20)` and `Query(min_length=1, max_length=20)`, matching the body's rule, and the 404 message is the constant `"Unknown sensor"` — no caller text is reflected. Re-verified: 2 000-character query → 422; 404 body → `{"detail":"Unknown sensor"}`. |

## Accepted for this exercise

- **No authentication on any endpoint.** SPEC.md specifies none, so every route is
  anonymous by design. It is still the dominant risk, and it is what makes the risks
  above remotely reachable at all. In anything real I would put an API-key or bearer
  dependency (key read from the environment, never literal in source) on
  `POST /readings` at minimum.
- **`/docs`, `/redoc` and `/openapi.json` are public.** Useful for this classwork and
  required by Step 5. In production: `FastAPI(docs_url=None, redoc_url=None, openapi_url=None)`
  or gate them behind the same auth dependency.
- **No secrets in the code.** A grep for key/token/password/credential patterns across
  the tracked files returned nothing — this category was already clean.
