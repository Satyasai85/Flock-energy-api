"""
main.py
-------
FastAPI application entry point.
Defines clean REST endpoints that proxy and transform data from the
legacy Urja Meter Ops portal.

Run with:
    uvicorn app.main:app --reload

Docs available at:
    http://localhost:8000/docs      (Swagger UI)
    http://localhost:8000/redoc     (ReDoc)
    http://localhost:8000/openapi.json
"""

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from app.client import UrjaClient
from app.config import PORTAL_BASE_URL, PORTAL_EMAIL, PORTAL_PASSWORD

app = FastAPI(
    title="Flock Energy — Urja Meter Ops API",
    version="1.0.0",
    description=(
        "Clean REST API wrapper over the legacy Urja Meter Ops portal. "
        "Exposes meter listings, individual meter details, energy consumption "
        "readings, and network hierarchy — all as structured JSON."
    ),
)

# Allow local frontends / tools to call this API
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["GET"],
    allow_headers=["*"],
)

# Single shared client instance; handles session and auto re-auth
client = UrjaClient(PORTAL_BASE_URL, PORTAL_EMAIL, PORTAL_PASSWORD)


# ------------------------------------------------------------------
# Health check
# ------------------------------------------------------------------

@app.get("/health", tags=["Health"])
def health():
    """Simple liveness check."""
    return {"status": "ok"}


# ------------------------------------------------------------------
# Meters
# ------------------------------------------------------------------

@app.get(
    "/api/v1/meters",
    tags=["Meters"],
    summary="List meters",
    response_description="Paginated list of smart meters",
)
def list_meters(
    q: str = Query(default="", description="Search by meter ID or serial number"),
    page: int = Query(default=1, ge=1, description="Page number (20 meters per page)"),
):
    """
    Returns a paginated list of smart meters from the portal.

    - **q**: optional search term (meter ID or serial number). Empty returns all.
    - **page**: page number, starting at 1. Each page contains up to 20 meters.
    - Total meters in the system: **403**.
    """
    try:
        return client.get_meters(q=q, page=page)
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Portal error: {e}")


@app.get(
    "/api/v1/meters/all",
    tags=["Meters"],
    summary="Get all meters (bulk)",
    response_description="Complete list of all 403 meters",
)
def list_all_meters():
    """
    Fetches all meters across all pages in a single response.
    Makes 21 sequential requests to the portal (one per page).
    Use this for bulk operations or building a local index.
    """
    try:
        meters = client.get_all_meters()
        return {"data": meters, "total": len(meters)}
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Portal error: {e}")


@app.get(
    "/api/v1/meters/{meter_id}",
    tags=["Meters"],
    summary="Get meter detail",
    response_description="Full meter details including network hierarchy",
)
def get_meter(meter_id: str):
    """
    Returns detailed information about a specific meter including its
    full position in the network hierarchy:
    Zone → Circle → Division → Subdivision → SubStation → Feeder → DT

    Meter IDs follow the pattern **J100000** through **J100402**.
    """
    try:
        return client.get_meter_detail(meter_id)
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Portal error: {e}")


@app.get(
    "/api/v1/meters/{meter_id}/consumption",
    tags=["Meters"],
    summary="Get meter energy consumption",
    response_description="Half-hourly energy readings for the meter",
)
def get_consumption(meter_id: str):
    """
    Returns half-hourly energy readings for a specific meter.

    Each reading contains:
    - **timestamp**: DD/MM/YYYY HH:mm format, every 30 minutes
    - **kwh**: cumulative active energy (float)
    - **kvah**: cumulative apparent energy (float)
    - **voltR**: R-phase voltage in volts (integer)
    """
    try:
        readings = client.get_meter_energy(meter_id)
        return {"meterId": meter_id, "count": len(readings), "readings": readings}
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Portal error: {e}")


# ------------------------------------------------------------------
# Hierarchy
# ------------------------------------------------------------------

@app.get(
    "/api/v1/hierarchy",
    tags=["Hierarchy"],
    summary="Get network hierarchy",
    response_description="Meters grouped by their DT (distribution transformer)",
)
def get_hierarchy():
    """
    Returns all meters grouped by their position in the network hierarchy.
    Built by fetching the full meter list (uses bulk endpoint).

    Structure: DT code → list of meters under that DT.

    Note: Full hierarchy detail (Zone/Circle/Division etc.) requires
    individual meter detail calls. This endpoint uses the fast bulk
    list which includes only dtCode per meter.
    """
    try:
        all_meters = client.get_all_meters()
        grouped: dict = {}
        for meter in all_meters:
            dt = meter.get("dtCode", "UNKNOWN")
            grouped.setdefault(dt, []).append(meter)
        return {
            "totalMeters": len(all_meters),
            "totalDTs": len(grouped),
            "hierarchy": grouped,
        }
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Portal error: {e}")


# ------------------------------------------------------------------
# Distribution Transformers
# ------------------------------------------------------------------

@app.get(
    "/api/v1/dts",
    tags=["Distribution Transformers"],
    summary="List distribution transformers",
    response_description="Paginated DT list",
)
def list_dts(
    page: int = Query(default=1, ge=1, description="Page number"),
):
    """
    Returns a paginated list of distribution transformers from the portal.
    """
    try:
        return client.get_dts(page=page)
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Portal error: {e}")
