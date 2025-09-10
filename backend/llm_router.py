import os
import json
from typing import Dict, Any
import httpx

PROVIDER = os.getenv("LLM_PROVIDER", "ollama")
OLLAMA_BASE = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "llama3.1:8b")

OPEN_WEBUI_BASE = os.getenv("OPEN_WEBUI_BASE_URL", "http://localhost:8080")
OPEN_WEBUI_MODEL = os.getenv("OPEN_WEBUI_MODEL", "llama3.1:8b")

INTENT_PROMPT = """You are an intent classifier for travel/food queries.
Given a user message, output strict JSON with keys:
- intent: one of ["places_search","directions","chitchat"]
- query: short search text if intent=places_search (e.g., "best ramen", "coffee")
- location: optional free-text area name if present (e.g., "in Jakarta", "near Kemang")
- notes: brief notes if helpful

Respond ONLY with JSON, no prose.
Message: {message}"""

async def ollama_complete(prompt: str) -> str:
    async with httpx.AsyncClient(timeout=120) as client:
        r = await client.post(f"{OLLAMA_BASE}/api/generate", json={"model": OLLAMA_MODEL, "prompt": prompt, "stream": False})
        r.raise_for_status()
        data = r.json()
        return data.get("response","")

async def openwebui_complete(prompt: str) -> str:
    # Open WebUI may proxy to underlying LLM; API schema can vary. Using a generic /api/chat/completions (OpenAI-like) if enabled.
    payload = {
        "model": OPEN_WEBUI_MODEL,
        "messages": [{"role":"user","content": prompt}],
        "temperature": 0.2,
        "stream": False
    }
    async with httpx.AsyncClient(timeout=120) as client:
        r = await client.post(f"{OPEN_WEBUI_BASE}/api/chat/completions", json=payload)
        r.raise_for_status()
        data = r.json()
        try:
            return data["choices"][0]["message"]["content"]
        except Exception:
            return json.dumps({"intent":"chitchat","query":None,"location":None,"notes":"fallback"})

async def classify_intent(message: str) -> Dict[str, Any]:
    prompt = INTENT_PROMPT.format(message=message)
    raw = await (ollama_complete(prompt) if PROVIDER == "ollama" else openwebui_complete(prompt))
    try:
        return json.loads(raw)
    except Exception:
        # Heuristic fallback
        m = message.lower()
        intent = "chitchat"
        if any(k in m for k in ["where to eat", "near me", "restaurant", "cafe", "coffee", "things to do", "places to go", "attraction"]):
            intent = "places_search"
        return {"intent": intent, "query": message, "location": None, "notes": "heuristic"}
