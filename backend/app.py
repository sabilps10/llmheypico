import os
from typing import List, Optional, Dict, Any
from fastapi import FastAPI, HTTPException, Depends, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from dotenv import load_dotenv
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address
from slowapi.middleware import SlowAPIMiddleware

from google_maps import text_search, place_details, compute_directions, to_public_place, embed_place_iframe
from llm_router import classify_intent

load_dotenv()

# Rate limiting
limiter = Limiter(key_func=get_remote_address, default_limits=[])
rpm = int(os.getenv("RATE_LIMIT_RPM","60"))
SEARCH_LIMIT = f"{rpm}/minute"

app = FastAPI(title="Local LLM + Google Maps Backend", version="0.1.0")
app.state.limiter = limiter
app.add_exception_handler(429, _rate_limit_exceeded_handler)
app.add_middleware(SlowAPIMiddleware)

# CORS
origins = [o.strip() for o in os.getenv("CORS_ORIGINS","http://localhost:5173").split(",")]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

class Location(BaseModel):
    lat: float
    lng: float

class ChatRequest(BaseModel):
    message: str
    user_location: Optional[Location] = None
    page_size: int = Field(default=8, ge=1, le=20)

class PlacesSearchRequest(BaseModel):
    query: str
    location: Optional[Location] = None
    page_size: int = Field(default=8, ge=1, le=20)

class DirectionsRequest(BaseModel):
    origin: Location
    destination_place_id: str
    travel_mode: str = Field(default="DRIVE")

@app.get("/health")
async def health():
    return {"status":"ok"}

@app.post("/chat")
@limiter.limit(SEARCH_LIMIT)
async def chat(req: ChatRequest, request: Request):
    # classify intent with local LLM
    intent = await classify_intent(req.message)
    if intent.get("intent") == "places_search":
        q = intent.get("query") or req.message
        loc = req.user_location.dict() if req.user_location else None
        data = await text_search(q, loc, page_size=req.page_size)
        places = [to_public_place(p, req.user_location.dict() if req.user_location else None) for p in data.get("places", [])]
        return {"intent":"places_search","query":q,"places":places}
    else:
        return {"intent":"chitchat","reply":"I can help you find places to go/eat. Try: 'best ramen in Jakarta near Kemang'."}

@app.post("/places/search")
@limiter.limit(SEARCH_LIMIT)
async def places_search(req: PlacesSearchRequest, request: Request):
    loc = req.location.dict() if req.location else None
    data = await text_search(req.query, loc, page_size=req.page_size)
    places = [to_public_place(p, req.location.dict() if req.location else None) for p in data.get("places", [])]
    return {"places": places}

@app.get("/places/{place_id}")
@limiter.limit(SEARCH_LIMIT)
async def places_details(place_id: str, request: Request):
    detail = await place_details(place_id)
    return detail

@app.post("/directions")
@limiter.limit(SEARCH_LIMIT)
async def directions(req: DirectionsRequest, request: Request):
    data = await compute_directions(req.origin.dict(), req.destination_place_id, req.travel_mode)
    return data

@app.get("/maps/embed/iframe")
async def maps_embed_iframe(place_id: str, width: str = "100%", height: str = "360"):
    """
    Convenience endpoint that returns an iframe snippet. This may include a browser key if configured.
    """
    return {"iframe": embed_place_iframe(place_id, width, height)}
