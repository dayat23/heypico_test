"""
Google Maps Places API (New) service.

Security & cost notes:
- The API key used here is the BACKEND key. It is never sent to the browser.
- We use the X-Goog-FieldMask header to request ONLY the fields we need, which
  keeps us on the cheaper "Essentials" SKU (places.id, displayName, location,
  formattedAddress, rating, userRatingCount, types).
- A TTL cache + a daily-call counter give us defense-in-depth on top of
  whatever quotas you set in Google Cloud Console.
"""
from __future__ import annotations

import logging
import urllib.parse
from datetime import date
from typing import Any, Dict, List, Optional

import httpx
from cachetools import TTLCache

from app.config import get_settings
from app.schemas import Place, UserLocation

logger = logging.getLogger(__name__)

PLACES_TEXT_SEARCH_URL = "https://places.googleapis.com/v1/places:searchText"

# Only the fields we actually need -> cheaper SKU + less data over the wire.
FIELD_MASK = ",".join([
    "places.id",
    "places.displayName",
    "places.formattedAddress",
    "places.location",
    "places.rating",
    "places.userRatingCount",
    "places.types",
])


class DailyCapExceeded(RuntimeError):
    """Raised when the defensive daily cap on Maps calls is hit."""


class MapsService:
    def __init__(self) -> None:
        settings = get_settings()
        self._api_key = settings.GOOGLE_MAPS_BACKEND_API_KEY
        self._max_results = settings.MAX_PLACES_RESULTS
        self._daily_cap = settings.DAILY_MAPS_CALL_CAP
        # Cache: key = (query, lat_rounded, lng_rounded) -> List[Place]
        self._cache: TTLCache = TTLCache(maxsize=512, ttl=settings.PLACES_CACHE_TTL)
        self._call_count: int = 0
        self._call_count_date: date = date.today()

    def _bump_counter(self) -> None:
        today = date.today()
        if today != self._call_count_date:
            self._call_count = 0
            self._call_count_date = today
        if self._call_count >= self._daily_cap:
            raise DailyCapExceeded(
                f"Daily Maps API call cap reached ({self._daily_cap}). "
                "Adjust DAILY_MAPS_CALL_CAP or wait until tomorrow."
            )
        self._call_count += 1

    @staticmethod
    def _build_directions_url(place_id: str, name: str) -> str:
        # Google Maps universal URL for directions
        # https://developers.google.com/maps/documentation/urls/get-started
        params = {
            "api": "1",
            "destination": name,
            "destination_place_id": place_id,
        }
        return "https://www.google.com/maps/dir/?" + urllib.parse.urlencode(params)

    @staticmethod
    def _build_place_url(place_id: str) -> str:
        params = {"q": f"place_id:{place_id}"}
        return "https://www.google.com/maps/search/?api=1&" + urllib.parse.urlencode(params)

    def _normalize_place(self, raw: Dict[str, Any]) -> Optional[Place]:
        try:
            loc = raw["location"]
            place_id = raw["id"]
            name = raw["displayName"]["text"]
            return Place(
                place_id=place_id,
                name=name,
                address=raw.get("formattedAddress"),
                lat=loc["latitude"],
                lng=loc["longitude"],
                rating=raw.get("rating"),
                user_ratings_total=raw.get("userRatingCount"),
                types=raw.get("types", []),
                directions_url=self._build_directions_url(place_id, name),
                place_url=self._build_place_url(place_id),
            )
        except (KeyError, TypeError) as exc:
            logger.warning("Skipping malformed place: %s", exc)
            return None

    async def search_text(
        self,
        query: str,
        location_bias: Optional[UserLocation] = None,
    ) -> List[Place]:
        """Search places by free-text query, optionally biased to a user location."""
        # Cache key — round coords so close queries reuse cache
        cache_key = (
            query.lower().strip(),
            round(location_bias.lat, 3) if location_bias else None,
            round(location_bias.lng, 3) if location_bias else None,
        )
        if cache_key in self._cache:
            logger.info("Places cache HIT: %s", cache_key)
            return self._cache[cache_key]

        self._bump_counter()

        body: Dict[str, Any] = {
            "textQuery": query,
            "maxResultCount": self._max_results,
        }
        if location_bias:
            body["locationBias"] = {
                "circle": {
                    "center": {
                        "latitude": location_bias.lat,
                        "longitude": location_bias.lng,
                    },
                    "radius": 5000.0,  # 5 km
                }
            }

        headers = {
            "Content-Type": "application/json",
            "X-Goog-Api-Key": self._api_key,
            "X-Goog-FieldMask": FIELD_MASK,
        }

        async with httpx.AsyncClient(timeout=10.0) as client:
            try:
                resp = await client.post(PLACES_TEXT_SEARCH_URL, json=body, headers=headers)
                resp.raise_for_status()
            except httpx.HTTPStatusError as exc:
                logger.error("Places API error %s: %s", exc.response.status_code, exc.response.text)
                raise
            except httpx.RequestError as exc:
                logger.error("Places API network error: %s", exc)
                raise

        data = resp.json()
        places_raw = data.get("places", [])
        places = [p for p in (self._normalize_place(r) for r in places_raw) if p is not None]

        self._cache[cache_key] = places
        logger.info("Places API call: query=%r results=%d daily_count=%d",
                    query, len(places), self._call_count)
        return places


# Module-level singleton — cheap to share, holds the cache
_maps_service: Optional[MapsService] = None


def get_maps_service() -> MapsService:
    global _maps_service
    if _maps_service is None:
        _maps_service = MapsService()
    return _maps_service
