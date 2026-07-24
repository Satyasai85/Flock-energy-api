"""
client.py
---------
Adapter layer that handles all communication with the legacy Urja Meter Ops portal.
Responsibilities:
  - Login and session management (cookie-based, better-auth library)
  - Auto re-authentication when session expires (1-hour TTL)
  - Data fetching from portal endpoints
  - Devalue decoding for SvelteKit __data.json responses
  - Type normalization (string numbers → float/int)
"""

import httpx
from app.config import PORTAL_BASE_URL, PORTAL_EMAIL, PORTAL_PASSWORD


class UrjaClient:
    def __init__(self, base_url: str = PORTAL_BASE_URL,
                 email: str = PORTAL_EMAIL,
                 password: str = PORTAL_PASSWORD):
        self.base_url = base_url.rstrip("/")
        self.email = email
        self.password = password
        # httpx.Client persists cookies across requests automatically
        self.client = httpx.Client(timeout=15.0)
        self.login()

    # ------------------------------------------------------------------
    # Authentication
    # ------------------------------------------------------------------

    def login(self) -> None:
        """
        POST /login with form-encoded credentials.
        SvelteKit requires Origin + Referer headers or it rejects with 403.
        On success the server sets __Secure-better-auth.session_token cookie.
        """
        resp = self.client.post(
            f"{self.base_url}/login",
            data={"email": self.email, "password": self.password},
            headers={
                "Origin": self.base_url,
                "Referer": f"{self.base_url}/login",
            },
        )
        if resp.status_code != 200:
            raise Exception(f"Login failed with status {resp.status_code}: {resp.text}")

    def _get(self, path: str, **kwargs) -> httpx.Response:
        """
        GET wrapper with automatic re-authentication on session expiry.
        Session cookie TTL is 1 hour (Max-Age=3600).
        """
        resp = self.client.get(f"{self.base_url}{path}", **kwargs)
        # Detect expired session: redirect to login page or 401/403
        if resp.status_code in (401, 403) or (
            resp.status_code == 200 and "Sign in" in resp.text[:500]
        ):
            self.login()
            resp = self.client.get(f"{self.base_url}{path}", **kwargs)
        return resp

    # ------------------------------------------------------------------
    # Portal data methods
    # ------------------------------------------------------------------

    def get_meters(self, q: str = "", page: int = 1) -> dict:
        """
        GET /portal/meters/search?q=&page=N
        Returns paginated list of meters.
        q="" returns all meters (403 total, 20 per page, 21 pages).
        """
        resp = self._get("/portal/meters/search", params={"q": q, "page": page})
        resp.raise_for_status()
        return resp.json()

    def get_all_meters(self) -> list:
        """
        Fetches all 403 meters by paginating through all 21 pages.
        Used for bulk operations or hierarchy building.
        """
        all_meters = []
        page = 1
        while True:
            data = self.get_meters(q="", page=page)
            all_meters.extend(data.get("data", []))
            total = data.get("total", 0)
            if len(all_meters) >= total:
                break
            page += 1
        return all_meters

    def get_meter_detail(self, meter_id: str) -> dict:
        """
        GET /meters/{id}/__data.json
        Returns meter details + full network hierarchy.
        Response uses SvelteKit's devalue encoding (flat reference array).
        """
        resp = self._get(f"/meters/{meter_id}/__data.json")
        resp.raise_for_status()
        return self._decode_meter_detail(resp.json(), meter_id)

    def get_meter_energy(self, meter_id: str) -> list:
        """
        GET /portal/meters/{id}/energy
        Returns half-hourly energy readings.
        All values come as strings; we normalize to float/int.
        """
        resp = self._get(f"/portal/meters/{meter_id}/energy")
        resp.raise_for_status()
        raw = resp.json().get("data", [])
        return [
            {
                "timestamp": r["timestamp"],          # "DD/MM/YYYY HH:mm"
                "kwh": float(r["kwh"]),
                "kvah": float(r["kvah"]),
                "voltR": int(r["voltR"]),
            }
            for r in raw
        ]

    def get_dts(self, page: int = 1) -> dict:
        """
        GET /portal/dts?page=N
        Returns distribution transformer list.
        """
        resp = self._get("/portal/dts", params={"page": page})
        resp.raise_for_status()
        return resp.json()

    # ------------------------------------------------------------------
    # Devalue decoder for SvelteKit __data.json
    # ------------------------------------------------------------------

    def _decode_meter_detail(self, payload: dict, meter_id: str) -> dict:
        """
        SvelteKit serialises server load() data using the 'devalue' format:
        a flat array where integers are indices into that same array.
        This decoder resolves those references into a plain nested dict.
        """
        nodes = payload.get("nodes", [])

        # Find the node that contains meter data (has meterId reference)
        data_node = None
        for node in nodes:
            if (
                node
                and isinstance(node, dict)
                and node.get("type") == "data"
                and isinstance(node.get("data"), list)
                and len(node["data"]) > 1
                and isinstance(node["data"][0], dict)
                and "meterId" in node["data"][0]
            ):
                data_node = node
                break

        if not data_node:
            return {"meterId": meter_id, "error": "detail not found"}

        arr = data_node["data"]

        def resolve(ref):
            """Recursively resolve devalue integer references."""
            if isinstance(ref, int) and 0 <= ref < len(arr):
                val = arr[ref]
                if val is ref:          # avoid infinite self-reference
                    return val
                return resolve(val)
            if isinstance(ref, dict):
                return {k: resolve(v) for k, v in ref.items()}
            if isinstance(ref, list):
                return [resolve(v) for v in ref]
            return ref

        root = resolve(arr[0])          # root is {meterId, detail, hierarchy}

        # Resolve the detail parameters list
        params = {}
        detail_data = resolve(root.get("detail", {}).get("data", []))
        for item in detail_data:
            if isinstance(item, dict) and "parameterName" in item:
                name = resolve(item["parameterName"])
                value = resolve(item["parameterValue"])
                params[name] = value

        # Resolve the hierarchy dict
        hierarchy = resolve(root.get("hierarchy", {}))

        return {
            "meterId": resolve(root.get("meterId")),
            "serialNo": params.get("Serial No"),
            "make": params.get("Make"),
            "phaseType": params.get("Phase Type"),
            "installStatus": params.get("Installation Status"),
            "installType": params.get("Installation Type"),
            "hierarchy": {
                "zone": hierarchy.get("Zone"),
                "circle": hierarchy.get("Circle"),
                "division": hierarchy.get("Division"),
                "subdivision": hierarchy.get("Subdivision"),
                "subStation": hierarchy.get("Sub Station"),
                "feeder": hierarchy.get("Feeder"),
                "dt": hierarchy.get("DT"),
            },
        }
