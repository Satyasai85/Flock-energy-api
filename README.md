# Flock Energy — Urja Meter Ops API

A clean REST API wrapper over the legacy **Urja Meter Ops** portal.

The portal has no native API — field staff access it manually via a browser.
This service automates authentication, fetches data programmatically, decodes
the portal's internal formats, and exposes well-structured JSON endpoints.

---

## What's Built

| Your API Endpoint | Portal source |
|---|---|
| `GET /api/v1/meters` | `/portal/meters/search?q=&page=N` |
| `GET /api/v1/meters/all` | All 21 pages paginated automatically |
| `GET /api/v1/meters/{id}` | `/meters/{id}/__data.json` (devalue decoded) |
| `GET /api/v1/meters/{id}/consumption` | `/portal/meters/{id}/energy` |
| `GET /api/v1/hierarchy` | Built from bulk meter list grouped by DT |
| `GET /api/v1/dts` | `/portal/dts?page=N` |

---

## Setup & Run

### Requirements
- Python 3.10+
- Internet access (connects to the live portal)

### Install

```bash
pip install -r requirements.txt
```

### Configure

Create a local `.env` file from `.env.example` and fill in the portal credentials:

```bash
PORTAL_BASE_URL=https://urja-ops.flockenergy.tech
PORTAL_EMAIL=your-portal-email
PORTAL_PASSWORD=your-portal-password
```

### Run

```bash
uvicorn app.main:app --reload
```

Server starts at: `http://localhost:8000`

### Interactive docs (auto-generated)

- Swagger UI: `http://localhost:8000/docs`
- ReDoc: `http://localhost:8000/redoc`
- OpenAPI JSON: `http://localhost:8000/openapi.json`

### Deploy on Render

This repo includes `render.yaml` for a Render web service.

Set these environment variables in Render:

```bash
PORTAL_BASE_URL=https://urja-ops.flockenergy.tech
PORTAL_EMAIL=your-portal-email
PORTAL_PASSWORD=your-portal-password
```

Render start command:

```bash
uvicorn app.main:app --host 0.0.0.0 --port $PORT
```

---

## Sample Requests

**List meters (page 1):**
```bash
curl http://localhost:8000/api/v1/meters
```

**Search for a specific meter:**
```bash
curl "http://localhost:8000/api/v1/meters?q=J100005"
```

**Get meter detail + hierarchy:**
```bash
curl http://localhost:8000/api/v1/meters/J100001
```
```json
{
  "meterId": "J100001",
  "serialNo": "GE84132",
  "make": "L&T",
  "phaseType": "single",
  "installStatus": "Installed",
  "installType": "CT Operated",
  "hierarchy": {
    "zone": "Jaipur Zone 2 (Z-02)",
    "circle": "Circle 2 (C-02)",
    "division": "Division 2 (D-02)",
    "subdivision": "Subdivision 2 (SD-02)",
    "subStation": "Substation 2 (SS-02)",
    "feeder": "Feeder 2 (F-002)",
    "dt": "Mansarovar DT 2 (DT-002)"
  }
}
```

**Get consumption readings:**
```bash
curl http://localhost:8000/api/v1/meters/J100001/consumption
```
```json
{
  "meterId": "J100001",
  "count": 336,
  "readings": [
    {
      "timestamp": "23/06/2026 23:30",
      "kwh": 48438.74,
      "kvah": 52313.84,
      "voltR": 226
    }
  ]
}
```

**Get network hierarchy (all meters grouped by DT):**
```bash
curl http://localhost:8000/api/v1/hierarchy
```

**Health check:**
```bash
curl http://localhost:8000/health
```

---

## Project Structure

```
flock-energy-api/
├── app/
│   ├── __init__.py
│   ├── main.py       # FastAPI routes
│   ├── client.py     # Portal adapter (login, fetch, decode)
│   └── config.py     # Environment-based portal configuration
├── PROTOCOL.md       # How the legacy portal actually works
├── REFLECTION.md     # Reflection questions answered
├── README.md         # This file
├── openapi.json      # Export from /openapi.json after running
└── requirements.txt
```

---

## Architecture & Design Decisions

**Why Python + FastAPI?**
FastAPI auto-generates OpenAPI docs, has excellent type annotation support, and
is fast to write. `httpx` is used instead of `requests` because it has a cleaner
API and better async upgrade path.

**Single shared client instance**
A single `UrjaClient` is instantiated at startup and shared across all requests.
This keeps one persistent session alive rather than logging in per request (which
would be slow and might hit rate limits). Trade-off: not safe for multi-worker
deployments without a shared session store.

**Auto re-authentication**
The portal session expires after 1 hour. The client detects 401/403 responses
and automatically re-logs-in before retrying. This is transparent to API callers.

**Devalue decoding done in Python**
SvelteKit's `__data.json` format uses a compact reference-based encoding.
Rather than depending on a JS runtime or a third-party devalue library,
a minimal recursive resolver is implemented directly in `client.py`. It's
~20 lines and only handles the subset of devalue features the portal actually uses.

**No caching**
Data is fetched live from the portal on every request. For a production system,
a short TTL cache (e.g. 5 minutes for meter lists, longer for static detail)
would reduce portal load significantly.

---

## What Was Intentionally Left Out

- **Authentication on the wrapper API itself** — no API keys or auth on our endpoints.
  Adding it would be straightforward (FastAPI's `Depends` + a simple token check).
- **Caching** — all requests hit the portal live. Simple to add with `functools.lru_cache`
  or Redis.
- **Async** — `httpx.Client` (sync) is used. Switching to `httpx.AsyncClient` + `async def`
  routes would improve throughput under concurrent load.
- **Transformer detail** — the `/portal/dts` endpoint returns the same meter-level data as
  the meter search endpoint (likely a portal bug). Transformer hierarchy detail is available
  embedded in each meter's detail response.

---

## What I'd Improve With More Time

- Add proper caching with configurable TTLs per endpoint
- Switch to async httpx for better concurrency
- Add API key authentication on the wrapper
- Expose date-range filtering on the consumption endpoint
- Build a small frontend dashboard (consumption chart, map of meters)
- Add more robust error handling with typed error responses
- Write integration tests that mock the portal responses

---

## Reflection

See [REFLECTION.md](./REFLECTION.md)

## Protocol

See [PROTOCOL.md](./PROTOCOL.md) for a full write-up of how the legacy portal works.
