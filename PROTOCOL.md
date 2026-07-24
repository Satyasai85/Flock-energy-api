# PROTOCOL.md — Urja Meter Ops Portal: Reverse-Engineered Behaviour

Discovered by manual browser inspection (Chrome DevTools Network tab) and curl testing.

---

## 1. Tech Stack

The portal is a **SvelteKit** application (identified from `X-Sveltekit-Page` response header,
`__sveltekit_*` JS variables, and `_app/immutable/` asset paths).

Authentication is handled by the **better-auth** library (identified from the session cookie name
`__Secure-better-auth.session_token`).

Hosted at: `https://urja-ops.flockenergy.tech` (IP: 40.81.245.103:443)

---

## 2. Authentication

### Login request

```
POST /login
Content-Type: application/x-www-form-urlencoded
Origin: https://urja-ops.flockenergy.tech
Referer: https://urja-ops.flockenergy.tech/login

Body: email=<PORTAL_EMAIL>&password=<PORTAL_PASSWORD>
```

**Important quirk**: SvelteKit enforces a same-origin check on POST form actions.
Requests without a matching `Origin` header are rejected with `403 Forbidden` and the message
`"Cross-site POST form submissions are forbidden"`. The `Origin` and `Referer` headers
must be present and match the portal's own domain.

### Login response

```
HTTP/1.1 200 OK
Content-Type: application/json
Set-Cookie: __Secure-better-auth.session_token=<token>; Max-Age=3600; Path=/; HttpOnly; Secure; SameSite=Lax

{"type":"redirect","status":303,"location":"/meters"}
```

Note: The HTTP status is 200 even though the JSON body says 303. SvelteKit returns 200
and lets client-side JavaScript handle the navigation — it is not a real HTTP redirect.

### Session

- Cookie name: `__Secure-better-auth.session_token`
- TTL: **3600 seconds (1 hour)** — client must re-login after expiry
- Flags: `HttpOnly; Secure; SameSite=Lax`
- Must be sent as a `Cookie:` header on all subsequent requests

---

## 3. Endpoints Discovered

### 3.1 Meter List (Bulk Search)

```
GET /portal/meters/search?q=&page=1
Cookie: __Secure-better-auth.session_token=<token>
```

**Response:**
```json
{
  "data": [
    {
      "meterId": "J100001",
      "serialNo": "GE84132",
      "make": "L&T",
      "phaseType": "single",
      "installStatus": "Installed",
      "dtCode": "DT-002"
    }
  ],
  "total": 403,
  "page": 1,
  "pageSize": 20
}
```

- `q=` (blank) returns all meters, unfiltered
- `q=J100005` filters to exact meter ID match
- `pageSize` is fixed at 20 server-side; passing `pageSize=500` is ignored
- Total meters: **403** across **21 pages**
- Known makes: HPL, L&T, Genus, Allied, Secure
- Known statuses: Installed, Faulty, Decommissioned

### 3.2 Meter Detail + Network Hierarchy

```
GET /meters/{meterId}/__data.json
Cookie: __Secure-better-auth.session_token=<token>
```

This is SvelteKit's internal server load data endpoint. The `__data.json` suffix
instructs SvelteKit to return the page's server-loaded data as JSON rather than
rendering full HTML.

**Response format** (devalue-encoded — see section 4):
```json
{
  "type": "data",
  "nodes": [
    {"type": "skip"},
    {"type": "skip"},
    {
      "type": "data",
      "data": [ ...flat reference array... ],
      "uses": {"params": ["id"]}
    }
  ]
}
```

**Decoded data for J100001:**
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

### 3.3 Energy / Consumption Readings

```
GET /portal/meters/{meterId}/energy
Cookie: __Secure-better-auth.session_token=<token>
```

**Response:**
```json
{
  "data": [
    {
      "timestamp": "23/06/2026 23:30",
      "kwh": "48438.74",
      "kvah": "52313.84",
      "voltR": "226"
    }
  ]
}
```

- Readings are **half-hourly** (every 30 minutes)
- All numeric values returned as **strings** — must be parsed to float/int
- `timestamp` format: `DD/MM/YYYY HH:mm`
- `kwh`: cumulative active energy (kWh)
- `kvah`: cumulative apparent energy (kVAh)
- `voltR`: R-phase voltage in volts

### 3.4 Distribution Transformers List

```
GET /portal/dts?page=1
Cookie: __Secure-better-auth.session_token=<token>
```

Returns same shape as `/portal/meters/search`. Appears to return meter-level
data (same fields, same 403 total) rather than transformer-level records.
Likely a portal data quirk or bug — the DT detail and meter-to-DT mapping
is more reliably obtained from the meter detail hierarchy fields.

---

## 4. SvelteKit Devalue Encoding

The `__data.json` endpoint uses the **devalue** serialisation format.
Instead of duplicating repeated values, it stores everything in a single flat array
and uses integer indices as references.

**Example:**
```json
[{"meterId": 1, "hierarchy": 5}, "J100001", {...}, ...]
```
Here `1` and `5` are indices into the same array, not literal values.

**Decoding algorithm:**
1. Take the `data` array from the relevant node
2. Start from `data[0]` (the root object)
3. For any integer value `n`, substitute it with `data[n]` and resolve recursively
4. Dicts and arrays are resolved by recursively resolving their values

---

## 5. Endpoints That Do NOT Exist (404)

Tested and confirmed absent:
- `GET /portal/meters/{id}/consumption`
- `GET /portal/meters/{id}/readings`
- `GET /portal/consumption/{id}`
- `GET /portal/transformers/search`
- `GET /portal/dts/{dtCode}`
- `GET /portal/dts/{dtCode}/meters`
- `GET /meters/{id}/consumption/__data.json`

---

## 6. Quirks and Surprises

- The `/meters` UI page shows "0 total / No meters found" by default — the SvelteKit
  route requires a search query. The underlying `/portal/meters/search` API does NOT
  have this restriction (blank `q` works fine).
- The `pageSize` override is silently ignored — always returns 20 per page.
- Login returns HTTP 200 even for a successful redirect (SvelteKit convention).
- Cookie name starts with `__Secure-` which is a browser security prefix requiring HTTPS.
  curl handles this fine as long as you're connecting over HTTPS.
