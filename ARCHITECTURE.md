# Twiggy Genie architecture

[Setup and demo](README.md) · [Catalogue contract](data/README.md) · [Evaluation evidence](eval-alternatives.json)

## Request flow

```mermaid
flowchart TD
    External[External MCP client] -->|Bearer + Streamable HTTP| MCP[FastMCP /mcp]
    UI[React storefront] -->|Chat request| Agent[Genie controller]
    Agent -->|Selected turns only| LLM[Groq tool calling]
    UI -->|Short audio clip| Voice[Authenticated transcription endpoint]
    Voice --> Whisper[Groq Whisper]
    Agent -->|Tool events and final answer via SSE| UI
    Agent -->|Same MCP tools / per-user bearer| MCP
    UI -->|Auth and cart endpoints| REST[FastAPI REST]
    MCP --> Service[Commerce service and deterministic policies]
    REST --> Service
    Service --> DB[(SQLite)]
    Service --> Simulator[Order status calculated from elapsed time]
    REST -->|Order updates via SSE| UI
```

## Data model

- users: authenticated identity, password hash, JSON profile, monotonic cart revision, optional lower cart budget.
- tokens: hash of random bearer secret, user ID, expiry.
- restaurants: original dataset ID, city, structured catalogue JSON.
- dishes: original dataset ID, restaurant FK, structured dish JSON.
- cart_items: user ID + dish ID primary key, quantity.
- confirmations: hashed random ID, user ID, cart revision, total, expiry, consumed flag.
- orders: ID, user ID, immutable item/price/address snapshot, creation time, cancellation flag.
- genie_sessions: user ID, bounded conversation history, active request constraints, pending preview and approval state.

## Key decisions and trade-offs

- FastAPI and official Python MCP SDK in one process reduce deployment overhead. Both use the same deterministic service, not duplicated rules.
- SQLite WAL and write transactions suit a small single-instance prototype; the free demo loses user state on restart. Durable accounts need persistent storage. Horizontal scaling would require a shared database and coordinated session updates.
- Passwords use salted scrypt; opaque expiring tokens are stored as SHA-256 digests. Evaluation endpoint intentionally allows anonymous creation of fresh isolated demo users per required contract. Rate limiting and full production account recovery are not implemented.
- Restaurant descriptions are excluded from outbound API and MCP results using an explicit structured field allowlist. Raw descriptions remain in the original seeded data; they are never prompt context.
- Safety rules are based on supplied dataset labels, not ingredient cross-contamination guarantees. Profile settings cannot be overridden by tool arguments.
- Distance uses Haversine straight-line coordinates, multiplied by 1.25 as a road-distance proxy, with 25 km/h and a 3-minute handover. With no user coordinates, use the city centre. No geocoder or real routing service is used.
- The dataset's is_open is the availability authority, not the current wall-clock time. Multi-restaurant carts are supported; ETA is the maximum per-item ETA assuming parallel preparation/delivery. No invented taxes or delivery fees.
- Place order is a single atomic transaction: valid token + same user + unexpired + unused + cart revision/total match + recheck dietary and budget rules + snapshot + consume token + clear cart. External MCP assistants must ask the human; IDs enforce the preview-before-order protocol but cannot establish what someone typed in another app. Genie enforces the affirmative turn in its own agent controller.
- Simulator derives status from creation timestamp, advancing every 15 seconds by default; survives server restarts with a persistent database. This avoids background worker overhead.


## Genie agent

1. Authenticated chat request arrives. Load the user's server-side conversation state.
2. Connect to the MCP Streamable HTTP endpoint using that user's bearer token. Read the cart. Discover tool schemas for the planning path.
3. Convert discovered input schemas to Groq function definitions, withholding place_order and preview_order from the model.
4. For filter-only browsing and short portion requests, the controller can select tools directly. Otherwise, in a bounded loop, send conversation/profile (no address or coordinates) to Groq, execute tool calls with the SDK, feed structured results back. Enforce common request constraints in code.
5. For a valid nonempty cart change, the controller calls preview_order and shows the server snapshot. Store the confirmation ID in private session state. The confirmations table holds its digest. The model and chat events do not receive the ID.
6. A later explicit affirmative message is matched by the controller. If above ₹2,000, prompt a second time. Only then call place_order, which validates user/revision/expiry and consumes the token in a transaction.
7. SSE sends tool events as they occur and the final authoritative reply. Token-level text deltas are not implemented.

Use a per-user async lock in the single-worker prototype and store the conversation in SQLite. Multiple independent worker processes would need a distributed lock or transactional state transitions. Direct MCP clients remain responsible for human confirmation; Genie controls its own chat interface. No private provider reasoning, credentials or raw preview IDs are returned by chat.

## Search and alternative ranking

The controller stores the exact sequence of displayed dish IDs with the user’s session, along with the quantity, filters, cart revision and a 15-minute expiry. Before planning a turn, it separates this private list from the model context. A direct choice such as “select the last one and order it” resolves to one ID and uses the existing cart and preview tools. There is no second search. Invalid positions retain the list for a correction. A different search replaces it, and a successful selection consumes it. A changed cart or an expired list requires a new search.

[Commerce](backend/commerce.py) resolves a dish query against the catalogue before applying availability or price filters. This prevents a restaurant name from supplying unrelated matches when a dish is unaffordable. Chaat aliases use a dish family. A venue query still searches restaurant names.

For a no-match search with an empty cart, [Genie](backend/agent.py) can issue one additional read-only MCP search within its tool budget. It broadens the dish term or cuisine while keeping quantity, price, profile, exclusions, ETA and spice filters. Results are ranked by shared dish words, related categories, rating, total price and ETA. The response contains up to three distinct base dishes with combined prices. This is a heuristic over the returned candidates. No selection or confirmation is inferred.

## Browser state and delivery events

React uses a same-origin bearer token kept in sessionStorage. A new tab without a token gets an isolated guest via the evaluation endpoint. The browser shows server prices, quantity and total. The food photography is illustrative. A click on a restaurant opens its filtered menu. A successful manual edit clears the browser's pending preview.

The authenticated order history endpoint returns up to 20 snapshots for the caller. Non-cancelled purchases influence the ordering of matching search results. The browser uses the Asia/Kolkata hour for meal suggestions and never inserts an unfiltered dish. These suggestions are limited to the retrieved candidate set. The Orders drawer polls every 15 seconds. Chat subscribes to the most recent active order over authenticated SSE. The server rechecks ownership and sends status changes until the order is delivered or cancelled.

## Evaluation boundary

The evaluator starts one temporary server and seeds it from data/*.json. It creates a fresh bearer per intent and captures real chat events plus a final cart read. The agent never receives the expected answer or the intent ID. Grading rules live in scripts/evaluate.py. End-to-end results cover the initial user turn. Separate integration tests exercise follow-ups, checkout, consent, ownership and lifecycle.

## Speech and mixed-language requests

The mic uses a local Web Audio analyser to stop after 1.4 seconds of quiet following sustained sound, with manual stop and a 20-second limit. It sends a clip to /api/voice/transcribe, which forwards up to 2 MB from memory to Groq Whisper. Only Send posts a chat message. Browser speech synthesis reads the returned answer on request. Closing chat aborts capture and cancels playback. Groq returns the transcription as an editable draft.

The backend recognizes a limited vocabulary in Romanized Hindi and Devanagari. It converts supported amounts, diet, time and allergen modifiers into the existing controller constraints and dispatches through the same MCP tools. Explicit affirmative and negative turns use the existing approval state machine. Order tracking resolves the most recent order for the authenticated user. No second checkout endpoint or separate voice cart is used.

## Deployment boundary

The [multi-stage image](Dockerfile) builds the frontend with Node, then runs FastAPI as an unprivileged user. SQLite lives at `/state/twiggy.sqlite3`. The [free Render service](render.yaml) runs without a disk and reseeds the catalogue on restart. The separate [Render static preview](render-static.yaml) serves only the frontend with a generated catalogue of open venues and a browser-local sample cart. It has no server, MCP endpoint, checkout or credentials. The internal MCP connection uses loopback on the assigned port. External clients use the HTTPS host and `/mcp`. The host allowlist includes the Render hostname when present. Explicit `TWIGGY_PUBLIC_URL` takes precedence for custom domains.

The /evaluate page issues a separate test identity via the same public evaluation contract. Its bearer value stays in page memory until the tester copies it or leaves. The secret Groq key belongs only on the server. User-entered messages and relevant tool results may reach Groq. Profile address and coordinates are omitted from the initial model profile. Voice clips are forwarded from memory. Guest provisioning is public by design. Rate limits and monitoring for model usage are recommended before broad public traffic.
