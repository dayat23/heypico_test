# LLM Maps Assistant

A local-LLM chat application that returns Google Maps results when users ask
where to go, eat, or visit. Built with **FastAPI** (backend), **Angular 18**
(frontend), and **Ollama** (local LLM with tool-calling).

```
┌─────────────────┐     ┌──────────────────┐     ┌─────────────────┐
│  Angular 18 UI  │────▶│   FastAPI        │────▶│  Ollama (local) │
│  (chat + map)   │     │   - rate limit   │     │  llama3.1:8b    │
│                 │◀────│   - cache        │◀────│  tool calling   │
└─────────────────┘     │   - daily cap    │     └─────────────────┘
        │               │                  │              │
        │               │                  │              │ calls tool
        │ Maps JS API   │                  │              ▼
        ▼ (referrer-    │                  │     ┌─────────────────┐
   Google Maps           │                  │────▶│ Google Places   │
    embed                │                  │     │   API (New)     │
                        └──────────────────┘     └─────────────────┘
```

## How it works

1. User types something like *"best ramen in Surabaya"* or
   *"coffee shops near Tunjungan Plaza"*.
2. Frontend sends `{message, history, user_location?}` to `POST /api/chat`.
3. Backend calls Ollama with the message + a `search_places` tool definition.
4. Ollama decides to call the tool and emits `tool_calls`.
5. Backend executes the tool against Google Places API (New), feeds the JSON
   result back to Ollama.
6. Ollama writes a natural-language summary.
7. Backend returns `{reply, places[], map_center}`.
8. Frontend renders the reply in chat and the places as markers on an embedded
   Google Map, with "Directions" links that open in Google Maps.

---

## Prerequisites

- **Python 3.10+**
- **Node.js 18+** and npm
- **Ollama** installed locally — https://ollama.com/download
- A **Google Cloud account** (free tier gives ~$200 in Maps credits)

---

## Setup

### 1. Install and prepare Ollama

```bash
# After installing Ollama
ollama pull llama3.1:8b    # ~5GB — needs tool-calling support
ollama serve               # usually auto-runs after install
```

> **Why llama3.1:8b?** It's one of the most reliable open models for tool
> calling at a size that runs on a typical 16GB-RAM laptop. `qwen2.5:7b` is a
> good alternative.

### 2. Get two Google Maps API keys

Create a Google Cloud project, enable billing (you won't be charged within
free tier), then **create two separate API keys**:

#### Key A — BACKEND key (for Places API calls)
- Enable: **Places API (New)**
- Application restriction: **IP addresses** → add your server's public IP
  (or `127.0.0.1` for local dev)
- API restriction: only **Places API (New)**

#### Key B — FRONTEND key (for the embedded map)
- Enable: **Maps JavaScript API**
- Application restriction: **HTTP referrers**
  → add `http://localhost:4200/*` for dev, plus your prod domain
- API restriction: only **Maps JavaScript API**

> **Why two keys?** The backend key never leaves your server, so it can be
> locked to an IP. The frontend key MUST be in client code (the browser needs
> it to load the map), so we lock it to your domain via referrer restrictions
> and limit it to only the Maps JS API. If a key is leaked, blast radius is
> minimized.

Also set **quotas** in Google Cloud Console → APIs & Services → Quotas, e.g.
cap Places Text Search at 200/day during development.

### 3. Backend

```bash
cd backend
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env
# Edit .env and paste your BACKEND key into GOOGLE_MAPS_BACKEND_API_KEY
uvicorn app.main:app --reload --port 8000
```

Verify: open http://localhost:8000/api/health → `{"status":"ok",...}`

### 4. Frontend

Edit `frontend/src/index.html` — replace `GOOGLE_MAPS_FRONTEND_API_KEY` with
your **Frontend key**.

```bash
cd frontend
npm install
npm start
```

Open http://localhost:4200 — try *"coffee shops near Tunjungan Plaza"*.

---

## Security best practices implemented

| Concern | Implementation |
|---|---|
| API key separation | Two keys with different restrictions |
| Backend key never in browser | Stored in `.env`, only used server-side via `X-Goog-Api-Key` header |
| Frontend key restricted | HTTP referrer + API restriction in GCP |
| Rate limiting | `slowapi` — default 20 req/min per IP on `/api/chat` |
| CORS | Restricted to `ALLOWED_ORIGINS` from `.env` |
| Input validation | Pydantic — message length, history size capped |
| Field mask | Only request needed Places fields → cheaper SKU + smaller payload |
| Cost cap | `DAILY_MAPS_CALL_CAP` hard-stops calls if exceeded |
| Caching | `TTLCache` — identical queries within 5 min reuse the result |
| Tool iteration cap | `MAX_TOOL_ITERATIONS=3` — a buggy LLM can't loop forever |
| HTTPS-only links | Generated Maps URLs use `https://` |
| Error sanitization | Internal errors return generic 500, don't leak stack traces |

---

## Assumptions made

1. **Local LLM = Ollama.** The test allowed Open WebUI; I went with Ollama
   directly because Open WebUI is a *frontend* — we need a backend API, so
   talking to Ollama directly is simpler and gives us full control over the
   tool-calling loop. Open WebUI also uses Ollama under the hood.

2. **Tool-calling pattern over prompt-engineering.** Rather than prompting
   the LLM to output JSON we then parse, we use Ollama's native `tools`
   parameter (OpenAI-format). This is more reliable and the structured
   output is type-checked.

3. **Default location is Surabaya** since the test reviewer's context is
   Indonesia-based. Change `DEFAULT_CENTER` in `map.component.ts` if needed.
   If the user clicks "Use my location", their browser-reported coords
   override.

4. **Geolocation is opt-in.** The "Use my location" toggle triggers the
   browser permission prompt. The LLM only biases results to user location
   when both (a) the user has shared their location and (b) the LLM
   determines the query is a "near me" query.

5. **Places API (New) over legacy Places API.** Better field-mask billing,
   newer API surface, longer-term Google support.

6. **No auth / multi-user.** Single-user local app for the test scope. If
   productionized, add an auth layer (Auth0, Clerk, or session cookies) and
   per-user rate limits.

7. **Map provider switching is possible** but not implemented. The
   `MapsService` interface could be swapped for Mapbox or OpenStreetMap with
   minimal frontend changes.

8. **History capped at 20 messages.** The LLM context window is bounded; for
   a longer-lived app you'd want summarization or vector retrieval.

---

## Trying it out (example prompts)

- *"best ramen in Surabaya"*
- *"coffee shops near Tunjungan Plaza"*
- *"romantic dinner spots in Bali"*
- *"large mosques in Jakarta"*
- *"what's the weather like?"* ← LLM should answer without calling the tool

---

## Project structure

```
backend/
├── app/
│   ├── main.py              # FastAPI app, CORS, rate limit handler
│   ├── config.py            # Pydantic settings from .env
│   ├── schemas.py           # Request/response models
│   ├── routers/chat.py      # POST /api/chat
│   └── services/
│       ├── llm_service.py   # Ollama + tool-calling loop
│       └── maps_service.py  # Google Places API + cache + cap
├── requirements.txt
└── .env.example

frontend/
├── src/
│   ├── index.html           # Loads Maps JS SDK (FRONTEND key here)
│   ├── main.ts
│   ├── styles.css
│   ├── environments/
│   └── app/
│       ├── app.component.ts # Split layout (chat | map)
│       ├── app.config.ts
│       ├── services/chat.service.ts   # HTTP + shared signals
│       └── components/
│           ├── chat/        # Message list, input, places list
│           └── map/         # @angular/google-maps wrapper
├── package.json
└── angular.json
```

---

## Troubleshooting

**"Model X does not support tools"** → Use llama3.1, qwen2.5, mistral-nemo,
or another tool-calling model. Update `OLLAMA_MODEL` in `.env`.

**Map shows but is grey/empty** → Frontend key restriction is wrong. Check
the browser console for an InvalidKeyMapError or RefererNotAllowedMapError.

**Places API returns REQUEST_DENIED** → Backend key isn't authorized for
Places API (New), or IP restriction excludes your server IP.

**`/api/chat` returns 429** → Hit the per-IP rate limit, the daily cap, or
the LLM iteration cap. Check backend logs.
