"""Chat endpoint."""
import logging

from fastapi import APIRouter, HTTPException, Request
from slowapi import Limiter
from slowapi.util import get_remote_address

from app.config import get_settings
from app.schemas import ChatRequest, ChatResponse
from app.services.llm_service import get_llm_service
from app.services.maps_service import DailyCapExceeded

logger = logging.getLogger(__name__)

limiter = Limiter(key_func=get_remote_address)
router = APIRouter(prefix="/api", tags=["chat"])


@router.post("/chat", response_model=ChatResponse)
@limiter.limit(get_settings().RATE_LIMIT_CHAT)
async def chat(request: Request, body: ChatRequest) -> ChatResponse:
    """
    Send a user message to the local LLM. The LLM may call the search_places
    tool, in which case the response will also include places to render on the
    map. `request` is required as the first param for slowapi to read the IP.
    """
    llm = get_llm_service()
    try:
        reply, places = await llm.chat(
            user_message=body.message,
            history=body.history,
            user_location=body.user_location,
        )
    except DailyCapExceeded as exc:
        raise HTTPException(status_code=429, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        logger.exception("Chat handler failed")
        raise HTTPException(status_code=500, detail="Internal error") from exc

    # If we got places, suggest a map center (average of returned points,
    # or the user's location if provided)
    map_center = None
    if body.user_location:
        map_center = body.user_location
    elif places:
        avg_lat = sum(p.lat for p in places) / len(places)
        avg_lng = sum(p.lng for p in places) / len(places)
        from app.schemas import UserLocation
        map_center = UserLocation(lat=avg_lat, lng=avg_lng)

    return ChatResponse(reply=reply, places=places, map_center=map_center)
