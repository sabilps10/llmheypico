import os
from typing import Dict, Any, List, Optional
import httpx
from cachetools import TTLCache, cached

GOOGLE_PLACES_SEARCH_URL = "https://places.googleapis.com/v1/places:searchText"
GOOGLE_PLACES_DETAILS_URL = "https://places.googleapis.com/v1/{place_id}"
GOOGLE_DIRECTIONS_URL = "https://routes.googleapis.com/directions/v2:computeRoutes"  # New Routes API
GOOGLE_EMBED_BASE = "https://www.google.com/maps/embed/v1"
GOOGLE_MAPS_LINK_BASE = "https://www.google.com/maps/search/?api=1"
GOOGLE_DIRS_LINK_BASE = "https://www.google.com/maps/dir/?api=1"

SERVER_KEY = os.getenv("GOOGLE_MAPS_SERVER_KEY")
BROWSER_KEY = os.getenv("GOOGLE_MAPS_BROWSER_KEY")

# Simple in-memory caches
places_cache = TTLCache(maxsize=1024, ttl=300)  # 5 minutes
details_cache = TTLCache(maxsize=2048, ttl=600)  # 10 minutes

HEADERS = {
    "X-Goog-Api-Key": SERVER_KEY or "",
    "X-Goog-FieldMask": "*",
}

def browser_key_available() -> bool:
    return bool(BROWSER_KEY)

def maps_link_for_place(place_id: str) -> str:
    return f"{GOOGLE_MAPS_LINK_BASE}&query_place_id={place_id}"

def directions_link(origin_lat: float, origin_lng: float, dest_place_id: str) -> str:
    return f"{GOOGLE_DIRS_LINK_BASE}&origin={origin_lat}%2C{origin_lng}&destination=place_id:{dest_place_id}"

def embed_place_iframe(place_id: str, width: str = "100%", height: str = "360") -> str:
    """
    Returns an iframe snippet using Maps Embed API 'place' mode.
    This uses the browser key; ensure it's referrer-restricted.
    """
    if not BROWSER_KEY:
        # Return an embed URL template the frontend can complete.
        src = f"{GOOGLE_EMBED_BASE}/place?key={{YOUR_BROWSER_KEY}}&q=place_id:{place_id}"
    else:
        src = f"{GOOGLE_EMBED_BASE}/place?key={BROWSER_KEY}&q=place_id:{place_id}"
    return f'<iframe width="{width}" height="{height}" style="border:0" loading="lazy" allowfullscreen referrerpolicy="no-referrer-when-downgrade" src="{src}"></iframe>'

@cached(places_cache)
async def text_search(query: str, location_bias: Optional[Dict[str, float]] = None, page_size: int = 10) -> Dict[str, Any]:
    """
    Uses Places API (new) Text Search. location_bias can be {"latitude": ..., "longitude": ...}.
    """
    payload: Dict[str, Any] = {
        "textQuery": query,
        "pageSize": min(max(page_size, 1), 20),
    }
    if location_bias:
        payload["locationBias"] = {
            "circle": {
                "center": {"latitude": location_bias["lat"], "longitude": location_bias["lng"]},
                "radius": 5000.0
            }
        }
    async with httpx.AsyncClient(timeout=15) as client:
        r = await client.post(GOOGLE_PLACES_SEARCH_URL, headers=HEADERS, json=payload)
        r.raise_for_status()
        data = r.json()
        return data

@cached(details_cache)
async def place_details(place_id: str) -> Dict[str, Any]:
    url = GOOGLE_PLACES_DETAILS_URL.format(place_id=f"places/{place_id}")
    async with httpx.AsyncClient(timeout=15) as client:
        r = await client.get(url, headers=HEADERS)
        r.raise_for_status()
        return r.json()

async def compute_directions(origin: Dict[str, float], destination_place_id: str, travel_mode: str = "DRIVE") -> Dict[str, Any]:
    """
    Uses Routes API (v2) Directions.
    """
    payload = {
        "origin": {"location": {"latLng": {"latitude": origin["lat"], "longitude": origin["lng"]}}},
        "destination": {"placeId": destination_place_id},
        "travelMode": travel_mode,
        "computeAlternativeRoutes": False,
        "routeModifiers": {"avoidTolls": False, "avoidFerries": False, "avoidHighways": False},
        "units": "METRIC",
    }
    headers = {
        "X-Goog-Api-Key": SERVER_KEY or "",
        "X-Goog-FieldMask": "*",
    }
    async with httpx.AsyncClient(timeout=15) as client:
        r = await client.post(GOOGLE_DIRECTIONS_URL, headers=headers, json=payload)
        r.raise_for_status()
        return r.json()

def to_public_place(p: Dict[str, Any], user_origin: Optional[Dict[str, float]] = None) -> Dict[str, Any]:
    # Defensive reads due to nested fields
    pid = p.get("id") or p.get("placeId") or ""
    display_name = (p.get("displayName") or {}).get("text") or ""
    formatted_address = p.get("formattedAddress") or ""
    rating = p.get("rating")
    user_ratings_total = p.get("userRatingCount")
    location = (((p.get("location") or {}).get("latLng")) or {})
    lat = location.get("latitude")
    lng = location.get("longitude")

    item = {
        "place_id": pid,
        "name": display_name,
        "address": formatted_address,
        "rating": rating,
        "user_ratings_total": user_ratings_total,
        "location": {"lat": lat, "lng": lng} if lat and lng else None,
        "maps_link": maps_link_for_place(pid),
    }
    if user_origin and lat and lng:
        item["directions_link"] = directions_link(user_origin["lat"], user_origin["lng"], pid)
    if browser_key_available():
        item["embed_iframe"] = embed_place_iframe(pid)
    else:
        item["embed_iframe_template"] = embed_place_iframe(pid)
    return item
