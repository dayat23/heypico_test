"""Pydantic schemas for the chat API."""
from typing import List, Literal, Optional

from pydantic import BaseModel, Field


class ChatMessage(BaseModel):
    role: Literal["user", "assistant", "system"]
    content: str


class UserLocation(BaseModel):
    """Optional client-supplied location for 'near me' queries."""
    lat: float
    lng: float


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=1000)
    history: List[ChatMessage] = Field(default_factory=list, max_length=20)
    user_location: Optional[UserLocation] = None


class Place(BaseModel):
    place_id: str
    name: str
    address: Optional[str] = None
    lat: float
    lng: float
    rating: Optional[float] = None
    user_ratings_total: Optional[int] = None
    types: List[str] = Field(default_factory=list)
    # Pre-built URL to open Google Maps with directions to this place
    directions_url: str
    # Pre-built URL to open the place's Google Maps page
    place_url: str


class ChatResponse(BaseModel):
    reply: str
    places: List[Place] = Field(default_factory=list)
    # Suggested map center/zoom (frontend can use these to fit map)
    map_center: Optional[UserLocation] = None
