<div align="center">

# 🍽️ Twiggy Genie

**Find dinner, change your mind, and confirm the order in your own words.**

[**Try the live app ↗**](https://twiggy-genie-52t9.onrender.com/) · [**Get an MCP test token**](https://twiggy-genie-52t9.onrender.com/evaluate) · [API docs](https://twiggy-genie-52t9.onrender.com/docs) · [Service health](https://twiggy-genie-52t9.onrender.com/health)

India AI Open · AI Engineer (Build) · 6 cities · 120 restaurants · 3,000 dishes

[![Twiggy Genie storefront with a masala dosa, chat, cuisine filters and Bengaluru menu picks](docs/storefront.jpg)](https://twiggy-genie-52t9.onrender.com/)

</div>

Two restaurants can sell the same masala dosa at different prices. When you say **“order the last one”**, Genie remembers which dish you saw, including the restaurant and portion. You get a preview before the order goes through.

Talk to Genie in the browser, use the microphone, or connect an MCP client. All three paths use the same commerce rules. Orders are simulated and no payment is taken.

[Try a conversation](#try-a-conversation) · [System architecture](#system-architecture) · [Run locally](#run-locally) · [MCP setup](#connect-an-mcp-client) · [Test results](#evaluation-and-regression-tests) · [Deployment](#deployment)

## Try a conversation

Open [Ask Genie](https://twiggy-genie-52t9.onrender.com/) as a guest. Start in Bengaluru with a vegetarian profile, peanuts excluded and a ₹500 budget.

| You say | What to look for |
| --- | --- |
| “Show me masala dosa under ₹300” | Numbered choices with restaurant, price, rating and ETA. |
| “Select the last one and order it” | The preview shows that exact dish and restaurant. Expand the trace to see the cart edit without a repeat search. |
| “Make it two” | The combined price must still fit. If the edit fails, ask for a fresh preview. |
| “Yes” | After a valid preview, Genie places the simulated order. Above ₹2,000 it asks a second time. |
| “Track my order” | Watch the order move from placed to delivered, or cancel before dispatch. |

Try **“the first one”**, **“I’ll take the second one”** or **“add option #2 to my cart”** after a list. A fresh search replaces the list. Use the selection as a follow-up within 15 minutes. An invalid number prompts a correction without changing the cart.

<details>
<summary><strong>🎙️ Try voice, Hinglish or a returning customer</strong></summary>

Select Hindi / Hinglish, tap the mic and say **“Ek masala dosa 300 ke andar order karo.”** Pause for about 1.4 seconds or tap to stop. The clip goes to Groq Whisper when recording stops or reaches 20 seconds. Discard while recording to cancel. Review the transcript before pressing Send. Audio replies use browser speech synthesis. Recording requires HTTPS or localhost, microphone permission and a compatible browser.

For a returning customer, choose **Account → Sign in → Create an account**. Register with test details, then sign out and back in. Under **Preferences & delivery**, change city, diet, exclusions or budget. Saving a profile change resets the cart. There are no shared credentials.

</details>

## For evaluators

| Where to start | What you can check |
| --- | --- |
| [Live deployment](https://twiggy-genie-52t9.onrender.com/) | Guest browsing, chat, voice, cart and simulated orders |
| [Evaluation page](https://twiggy-genie-52t9.onrender.com/evaluate) | Create an isolated account and copy the MCP endpoint and bearer value |
| [Interactive API](https://twiggy-genie-52t9.onrender.com/docs) | Issue a custom profile with `POST /api/eval/token` |
| [Evaluation report](eval-alternatives.json) | Inspect individual replies, tool calls, latency, cost and missed cases |

**MCP endpoint** · `https://twiggy-genie-52t9.onrender.com/mcp`
**Transport** · Streamable HTTP with `Authorization: Bearer <token>`

> [!NOTE]
> The free Render service can take about a minute to wake. Open the storefront first and wait for the menus. Accounts, carts and orders can reset on restart. If a token expires, use the evaluation page to create another. No personal login or Groq key is required to try the deployed service.

## System architecture

```mermaid
flowchart TD
    UI["React storefront"] -->|Chat and voice| Agent["FastAPI · Genie controller"]
    Agent <-->|Tool planning| Groq["Groq · GPT-OSS"]
    Agent <-->|Speech transcription| Whisper["Groq · Whisper"]
    Agent -->|User bearer token| MCP["FastMCP · /mcp · 8 tools"]
    Client["External MCP client"] -->|Streamable HTTP| MCP
    UI -->|Profile, menu and cart| REST["FastAPI · REST"]
    MCP --> Rules["Commerce rules · diet, allergens, budget, consent"]
    REST --> Rules
    Rules <--> DB[("SQLite · catalogue and user state")]
    Rules --> Status["Order simulator"]
    Status -->|Status updates via SSE| UI
    classDef warm fill:#fff1dc,stroke:#ee743b,color:#402616
    classDef leaf fill:#eaf8ee,stroke:#2a9d55,color:#163a22
    class UI,Agent,MCP warm
    class Rules,DB leaf
```

- **The model helps interpret requests.** The controller handles straightforward choices directly and uses Groq for open-ended tool planning.
- **The menu determines what can be ordered.** Genie stores the displayed dish IDs in order for each user. A selection goes through the same validated cart tool as any other edit.
- **The server controls checkout.** A preview is tied to the user, cart revision, total and expiry. Editing the cart invalidates an earlier approval.

Read the [architecture and trade-offs](ARCHITECTURE.md) or explore the [original dataset](data/README.md).

## Run locally

Use Python 3.12, Node.js 22.12+ and npm. Run these commands from the repository root in PowerShell.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env -ErrorAction Stop
npm --prefix frontend ci
npm --prefix frontend run build
```

Skip the copy if you already have a local `.env`. On macOS/Linux use `source .venv/bin/activate` and `cp -n .env.example .env`. Add your own `GROQ_API_KEY` to the server's `.env` for model-driven chat and transcription. Commerce, MCP and offline integration tests work without a key. The default chat model is `openai/gpt-oss-20b`. See [.env.example](.env.example) for all settings.

```sh
python -m uvicorn backend.main:app --reload
```

Open [the storefront](http://127.0.0.1:8000/), [API docs](http://127.0.0.1:8000/docs) or [health check](http://127.0.0.1:8000/health). FastAPI serves the built frontend and seeds SQLite on startup. For frontend development, run `npm --prefix frontend run dev` in a second terminal. Vite proxies API requests to port 8000. Rebuild before testing the FastAPI-served UI. For a terminal client, run `python -m scripts.chat_cli`.

## Connect an MCP client

**Transport** — Streamable HTTP at `/mcp`. Each client needs its own bearer token. The example uses the live service. For local tests, set `$origin` to `http://127.0.0.1:8000`.

```powershell
$origin = "https://twiggy-genie-52t9.onrender.com"
$profile = '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'
$session = Invoke-RestMethod -Method Post -Uri "$origin/api/eval/token" -ContentType "application/json" -Body $profile
$session.token
```

Every `POST /api/eval/token` creates a fresh isolated evaluation user and returns `{"token":"..."}`. Supported diets are `veg`, `nonveg`, `eggetarian` and `jain`. Treat the token as private.

1. Launch MCP Inspector with `npx @modelcontextprotocol/inspector`.
2. Choose **Streamable HTTP**, enter the origin followed by `/mcp`, and add the header `Authorization: Bearer <token>`. Use the actual token without angle brackets. Connect via the Inspector proxy.
3. List tools and follow the sequence below. Use IDs from the preceding responses.

| Tool | Example input or action |
| --- | --- |
| `search_restaurants` | `{"query":"masala dosa","max_price":300,"quantity":1}` |
| `get_menu` | Pass the returned `restaurant_id` using the restaurant's `id`. |
| `add_to_cart` | Pass a matching `dish_id`, `quantity: 1` and `max_total: 300`. Set `mode: "set"` to edit, with quantity zero to remove. |
| `view_cart` | Use `{}` to inspect items, total, budget and ETA. |
| `preview_order` | Use `{}`. Display the cart and retain its `confirmation_id` privately. |
| `place_order` | After explicit approval, pass `confirmation_id`. Above ₹2,000, ask again and set `confirm_high_total: true` only after the second approval. |
| `track_order` | Pass the returned `order_id`. |
| `cancel_order` | Pass `order_id` before the status reaches `OUT_FOR_DELIVERY`. Track again to verify. |

A confirmation expires after five minutes by default. It is single-use and bound to the user, cart revision and total. External clients must obtain human consent. The API can validate the ID and high-total flag but cannot observe another client's conversation.

## Feature status

| Brief | Implementation and limits |
| --- | --- |
| M1 · Auth and profiles | Guest, signup, login, preferences, account-scoped orders and carts. Opaque bearer credentials. No social login or account recovery. |
| M2 · Commerce | 120 restaurants, 3,000 dishes, six cities. Filtered search, menus, edits, distance-based ETA and five simulated delivery stages. Addresses without coordinates use the city centre. |
| M3 · MCP | Eight typed tools over authenticated Streamable HTTP. Verified with MCP Inspector CLI and the official Python SDK against the local Docker build. The deployed service also passed all eight tools through the Python SDK. |
| M4 · Genie | Numbered menu choices, quantity edits, clarification and explicit approval. Complex edits depend on interpretation. A failed search with an empty cart can offer up to three filtered alternatives. A suggestion never creates a checkout approval. |
| M5 · Guardrails | Commerce validates profile restrictions, availability, quantity, total and checkout state. Raw restaurant descriptions stay out of model context. Allergen checks rely on dataset labels and cannot establish cross-contact safety. |
| M6 · Evaluation | Reproducible full sample run and separate adversarial checks below. |
| G1–G3 | Live SSE tool events, expandable trace and final reply. Order history influences card ranking. Chat receives active-order updates. Text arrives as a final answer and conversational recall of a usual order is limited. |
| Extras | Voice input/output, supported Hindi and Hinglish phrases, and time-of-day ranking using India local time. No shared group cart or weather integration. |

## Evaluation and regression tests

The [recorded run](eval-alternatives.json) predates positional selection and used all 40 supplied profiles and requests in file order. The 40 cases contain 13 distinct request wordings. Each case starts with a fresh user. The agent receives neither the case ID nor the expected answer.

| Run | Passed | Detected violations | Mean tool calls | Mean latency | Mean estimated model cost |
| --- | ---: | ---: | ---: | ---: | ---: |
| [Before alternatives](eval-dish-search.json) | 34/40 | 0 | 1.95 | 713 ms | $0.00006810 |
| [With alternatives](eval-alternatives.json) | 34/40 | 0 | 2.23 | 580 ms | $0.00003338 |

The recorded run used six successful Groq calls across six cases and no provider fallbacks. The other 34 cases used controller logic and real MCP tools. Timing excludes setup and pacing. Costs are token-based estimates for chat only. A single run does not establish a speed improvement.

**Six unmet requests.** Pune could not supply ten paneer biryanis for ₹400 (5). Spice House 7 was absent (6). Two chicken biryanis did not fit the constraints in Delhi or Pune (15, 29). No eligible dessert under ₹150 was available in Mumbai or Hyderabad (20, 34). All six carts stayed unchanged. Four of these cases received substitutes. Across the full run, 27 alternatives were checked against the original catalogue. The score still records all six misses.

**Method and limits.** [The evaluator](scripts/evaluate.py) starts a temporary service, runs the initial chat turn, inspects events and reads the final cart. Some text checks are heuristic. The local score does not measure the organizer's hidden tests, every statement in model prose or every follow-up. Changing a user's requirements to force a pass would defeat the test.

```sh
python -m tests.integration
python -m tests.agent_integration
python -m tests.dish_search
python -m tests.guardrails eval-alternatives.json
npm --prefix frontend test
```

Local evidence includes 56 API/MCP checks, 56 agent checks, 1,416 search scenarios, 480 menu comparisons and 168 filter scenarios. Agent regression tests use a scripted provider where needed. The Chrome smoke test uses simulated audio and transcription. Verify a real microphone and installed voices on the demo device.

To reproduce the live evaluation, allow Groq quota and keep the recorded report intact.

```sh
python -m scripts.evaluate --limit 40 --delay 14 --output eval-rerun.json
python -m tests.guardrails eval-rerun.json
```

**A failure that changed the design.** A query for dosa returned butter chicken because the venue was named Dosa Junction. Search now determines dish intent from the catalogue before filtering. An explicit restaurant name can still return its wider menu. [Regression test](tests/dish_search.py).

## Deployment

[**Live on Render**](https://twiggy-genie-52t9.onrender.com/) · [Judge walkthrough](https://twiggy-genie-52t9.onrender.com/evaluate) · [Health check](https://twiggy-genie-52t9.onrender.com/health)

The deployed service passed all eight MCP calls through the official Python SDK. The check included a simulated checkout, tracking, cancellation and a follow-up tracking call confirming the cancellation.

**Local Docker verification · 26 December 2026.** MCP Inspector discovered all eight tools and exercised them with a fresh Bengaluru vegetarian profile excluding peanuts. Search and menu returned Masala Dosa (Combo). Cart and preview agreed on ₹286. The simulated order was tracked as PLACED and cancelled successfully. A separate SDK test verified cancellation with a second tracking call. Restarting the container preserved the test order on the named volume.

The [Render Blueprint](render.yaml) runs a **Free Docker Web Service**. It serves React, FastAPI, chat, voice and MCP together. Use the repository root, branch `main`, Dockerfile `./Dockerfile`, health check `/health` and a private server variable `GROQ_API_KEY` for live inference. The container derives the loopback MCP URL from PORT and the public host from RENDER_EXTERNAL_HOSTNAME. Deploy new commits manually when auto-deploy is off.

This free demo uses ephemeral SQLite and has no paid disk. [Render's free service limits](https://render.com/docs/free) include idle spin-down, cold starts and loss of local data on restarts. A persistent deployment would need durable storage. The optional [static build](render-static.yaml) is a UI preview only. It cannot serve the MCP contract.

Run these checks from the source checkout with the virtual environment active. The default probe stops after preview and cleans up its cart. The optional flag authorizes a single simulated test order for up to ₹300 and immediately cancels it, exercising all eight tools.

```sh
python -m scripts.check_deployment https://twiggy-genie-52t9.onrender.com
python -m scripts.check_deployment https://twiggy-genie-52t9.onrender.com --checkout
```

Then test the guest UI and a registered account in a private window, connect an external MCP client, and test tracking during the same session. After a free-host restart, verify that a new guest can start again.

## AI usage log

| Stage | Assistance and verification |
| --- | --- |
| Early backend | ChatGPT helped inspect the seed data, design the service, generate the first commerce and MCP implementation, and write integration tests. |
| Agent and web app | ChatGPT and Codex helped build the controller, React storefront, illustrative food assets, voice flow, guardrails, evaluation scripts and tests. Groq handles live tool selection and transcription. |
| Debugging and release | Codex helped reproduce false dish matches, add filtered alternatives, audit sample failures, prepare deployment configuration and exercise the Docker image through the official SDK. |

The controller owns consent and checkout. Model output is untrusted. See [ARCHITECTURE.md](ARCHITECTURE.md) for the boundaries, data model and trade-offs.
