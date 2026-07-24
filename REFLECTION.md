# REFLECTION.md

## What assumptions did you make?

- The session is stable enough for a single shared client instance — one login at startup,
  re-login on expiry. In a multi-worker production setup this would need a shared session store.
- Meter IDs are sequential in the format J100000–J100402. This was confirmed by inspection
  but not exhaustively tested at the boundaries.
- The `/portal/meters/{id}/energy` endpoint returns the full available history in one call
  (no pagination). The response for J100000 contained ~336 readings (7 days at 30-min intervals)
  with no pagination envelope, so this appears to be the case.
- The `/portal/dts` endpoint returning meter-level data (identical to `/portal/meters/search`)
  is a portal quirk or bug, not intentional. Transformer hierarchy is reconstructed from
  meter detail records instead.

## Which part was most difficult, and how did you get unstuck?

The hardest part was understanding why the portal returned "No meters found" even after
a successful login. The `/meters` SvelteKit page genuinely requires a search query to show
results — blank search returns nothing in the UI. But the underlying `/portal/meters/search`
API endpoint (discovered by watching the browser Network tab) accepts a blank `q=` and
returns all 403 meters. The lesson: the UI behaviour and the API behaviour can be completely
different, and the Network tab is the ground truth.

The SvelteKit devalue encoding in `__data.json` responses was also initially confusing —
a flat array of mixed types where integers are references rather than values. Reading the
devalue library source and manually tracing a small example made it click.

## If you had another day, what would you improve?

- Add a proper cache layer (Redis or even in-memory with TTLs) so the portal isn't
  hit on every request. Meter detail and hierarchy data changes rarely; consumption
  data could be cached for 30 minutes safely.
- Switch to `httpx.AsyncClient` and `async def` route handlers for better concurrency.
  The sync client blocks the event loop during portal requests.
- Expose date-range parameters on the consumption endpoint once the portal's query
  parameters for that are confirmed.
- Build a small frontend: a consumption chart per meter, and a hierarchy tree explorer.
- Write proper integration tests that replay captured portal responses.

## What mistake did you make?

I initially assumed the login endpoint wanted `Content-Type: application/json` because the
portal returns JSON responses. It actually wants `application/x-www-form-urlencoded`
(a plain HTML form POST). The server returns `415 Unsupported Media Type` for JSON.
Separately, I assumed the `Origin` and `Referer` headers were optional — they're not;
SvelteKit's built-in CSRF protection rejects the POST with `403 Forbidden` without them.
Both mistakes wasted time that careful DevTools inspection at the start would have avoided.

## If you were reviewing your own submission, what would you criticise?

The devalue decoder in `client.py` is hand-rolled and only handles the subset of devalue
features the portal happens to use. It would silently mis-decode data if the portal used
other devalue features (Sets, Maps, BigInts, circular references). A more robust approach
would be to use the `devalue` npm package via a small Node.js helper, or find a Python
port. For this portal it works correctly, but it's not a general solution.

The single shared `UrjaClient` instance is also a concurrency hazard — if two requests
arrive simultaneously when the session has just expired, both will attempt to re-login
at the same time. A simple lock around the login call would fix this.
