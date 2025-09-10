# Local LLM + Google Maps Backend (FastAPI) + Demo

This project runs a local LLM (via Ollama or Open WebUI) and a secure backend that queries Google Maps (Places / Routes) to return places and map embeds. It includes a tiny static demo frontend.

## Features
- **/chat** endpoint: routes user text to local LLM for intent detection; if it's a places query, it calls Google Places API and returns results with:
  - Place details (name, address, rating)
  - A **referrer-restricted** Maps Embed iframe snippet
  - Direct **Open in Google Maps** and **Directions** links
- **/places/search**, **/places/{place_id}**, **/directions** endpoints
- Rate limiting, basic caching, CORS
- Clean separation of **server key** and **browser key** with the right restrictions

## Stack
- Backend: FastAPI + httpx + slowapi (rate limits) + cachetools (TTL)
- LLM: Ollama (default) with `llama3.1:8b` (configurable), or Open WebUI proxy
- Google: Places API (new) Text Search, Place Details; Routes API v2; Maps Embed API

## Prereqs
- Docker + Docker Compose
- A Google Cloud Project with billing enabled (new accounts get free Maps credits)
- **Two API keys**:
  1. `GOOGLE_MAPS_SERVER_KEY` (**server-side**): restrict by **server IP**, enable **Places API**, **Routes API**
  2. `GOOGLE_MAPS_BROWSER_KEY` (**browser-side**): restrict by **HTTP referrer** (e.g., `http://localhost:5173`, `http://localhost:3000`), enable **Maps Embed API**, **Maps JavaScript API**
- (Optional) Install `ollama` locally to pull models faster: https://ollama.com

## Security & Quotas Best Practices
- **Key separation**: never expose the server key to the browser. Only the browser key is used in iframes (referrer restricted).
- **Restrictions**:
  - Server key: **IP address** restriction; only the backend host can call Places/Routes.
  - Browser key: **HTTP referrer** restriction; only your allowed origins can load embeds.
- **Least-privilege**: enable only the APIs you actually use.
- **Rate limiting**: configured via `RATE_LIMIT_RPM` (default 60/min per IP).
- **Caching**: 5–10 min TTL caches reduce cost and latency.
- **Monitoring**: set **quotas** and **budget alerts** in Google Cloud Billing to avoid surprises.
- **Secrets**: use environment variables or a secrets manager (e.g., GCP Secret Manager) rather than hardcoding.

## Run (Docker Compose)
1. Copy the env template:
   ```bash
   cp backend/.env.example backend/.env
   # Fill in keys and models
   ```
2. Start services:
   ```bash
   docker compose up -d --build
   ```
3. Pull a model (first run):
   ```bash
   docker exec -it ollama ollama pull llama3.1:8b
   ```
4. Backend API docs:
   - http://localhost:8000/docs

5. Demo frontend (static):
   - Open `demo-frontend/index.html` in your browser. It calls `POST /chat` and renders iframes and links.
   - If your browser blocks mixed content, serve it with any static server (e.g., `npx serve demo-frontend`).

## API Quickstart
### POST /chat
```json
{
  "message": "best ramen near Kemang",
  "user_location": { "lat": -6.2607, "lng": 106.8106 },
  "page_size": 8
}
```
Returns:
```json
{
  "intent": "places_search",
  "query": "best ramen near Kemang",
  "places": [
    {
      "place_id": "....",
      "name": "Ramen House",
      "address": "Jl ...",
      "rating": 4.5,
      "user_ratings_total": 123,
      "location": {"lat": -6.2, "lng": 106.8},
      "maps_link": "https://www.google.com/maps/...",
      "directions_link": "https://www.google.com/maps/dir/?api=1&origin=...&destination=...",
      "embed_iframe": "<iframe ...>"
    }
  ]
}
```

### POST /places/search
```json
{
  "query": "coffee",
  "location": {"lat": -6.2, "lng": 106.8},
  "page_size": 8
}
```

### POST /directions
```json
{
  "origin": {"lat": -6.2, "lng": 106.8},
  "destination_place_id": "ChIJ...",
  "travel_mode": "DRIVE"
}
```

## Notes & Assumptions
- **Intent detection** uses your local LLM with a strict JSON instruction; if parsing fails, a heuristic fallback triggers.
- **Embeds**: We use Maps Embed API `place` mode via the **browser key**. For full interactivity (markers, custom overlays), load the Maps JavaScript API on a real frontend and render a map with a marker using the returned `location` lat/lng.
- **Directions**: For a lightweight UX, we also provide a `directions_link` that opens Google Maps directly.
- **Self-hosting**: Replace Ollama with other providers as desired; just implement `llm_router` accordingly.
- **Production hardening**: add auth (e.g., API keys / OAuth), structured logging, retries/backoff for Google calls, and persistent cache (Redis).

## Workflow Checklist (what reviewers should see)
- [x] Separate server/browser keys with correct restrictions
- [x] Env-driven config and Dockerized services
- [x] Rate limiting + CORS + caching
- [x] LLM-based intent routing
- [x] Clean API boundaries + typed schemas
- [x] Demo showing embedded map + directions/open links
- [x] Security recommendations + quotas/billing guidance

# Local LLM + Google Maps Integration

This project connects a **local LLM** (Ollama or Open WebUI) with **Google Maps APIs** so users can ask natural questions like *“Where’s the best ramen near me?”* and get real results with an **embedded map** or **directions link**.

---

## 🔑 Why Two API Keys?

Think of it like house keys:

- **Server Key** = the *backdoor key* 🗝️  
  Only your backend knows it. It can access the kitchen (Places API, Routes API).  
  It’s powerful but dangerous if stolen — so we lock it down by saying *“only this machine’s IP can use it.”*

- **Browser Key** = the *frontdoor key* 🚪  
  Your users see this one when they open the app. It can only open the living room (Maps Embed/JS).  
  Even if stolen, it only works when used from your house address (your website domain).

This separation keeps your billing safe and prevents abuse.

---