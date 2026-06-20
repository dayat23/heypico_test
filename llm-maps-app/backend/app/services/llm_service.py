"""
Ollama LLM service with tool calling.

Flow:
  1. We send the chat history + a `search_places` tool definition to Ollama.
  2. If the model decides to call the tool, we execute it via MapsService.
  3. We feed the tool's JSON result back to the model.
  4. The model produces a final natural-language reply.
  5. We return (reply_text, list[Place]) so the frontend can render both.

We cap tool-call iterations defensively (a buggy/looping model should not
exhaust our Maps quota).
"""
from __future__ import annotations

import json
import logging
from typing import Any, Dict, List, Optional, Tuple

import httpx

from app.config import get_settings
from app.schemas import ChatMessage, Place, UserLocation
from app.services.maps_service import get_maps_service

logger = logging.getLogger(__name__)

MAX_TOOL_ITERATIONS = 3

SYSTEM_PROMPT = """You are a helpful assistant that helps users find places to go, \
eat, visit, or get directions to. When the user asks about places, restaurants, cafes, \
landmarks, or anything location-related, ALWAYS call the `search_places` tool to get \
real, current data — do not invent place names or addresses.

After receiving tool results, write a short, friendly reply summarizing the top 2-3 \
options. Mention the place names exactly as returned. If the user gave a location and \
the tool returned no results, suggest broadening the search. If the question is not \
about places, just answer normally without calling any tool.

Respond in English."""

TOOLS_SCHEMA: List[Dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "search_places",
            "description": (
                "Search Google Maps for real places matching a free-text query. "
                "Use this whenever the user asks about restaurants, cafes, shops, "
                "landmarks, hotels, or anywhere they might want to go. "
                "Returns name, address, rating, and coordinates."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": (
                            "Search query, e.g. 'best ramen in Surabaya' or "
                            "'coffee shops near Tunjungan Plaza'. Include the "
                            "place type and the location."
                        ),
                    },
                    "near_user": {
                        "type": "boolean",
                        "description": (
                            "Set true if the user said 'near me' and we should "
                            "bias to their current location."
                        ),
                    },
                },
                "required": ["query"],
            },
        },
    }
]


class LLMService:
    def __init__(self) -> None:
        settings = get_settings()
        self._base_url = settings.OLLAMA_BASE_URL.rstrip("/")
        self._model = settings.OLLAMA_MODEL
        self._maps = get_maps_service()

    async def _ollama_chat(self, messages: List[Dict[str, Any]]) -> Dict[str, Any]:
        url = f"{self._base_url}/api/chat"
        payload = {
            "model": self._model,
            "messages": messages,
            "tools": TOOLS_SCHEMA,
            "stream": False,
            "options": {"temperature": 0.3},
        }
        async with httpx.AsyncClient(timeout=120.0) as client:
            resp = await client.post(url, json=payload)
            resp.raise_for_status()
            return resp.json()

    async def _execute_tool_call(
        self,
        name: str,
        arguments: Dict[str, Any],
        user_location: Optional[UserLocation],
    ) -> Tuple[str, List[Place]]:
        """Run the tool, return (json_string_for_LLM, places_for_frontend)."""
        if name != "search_places":
            return json.dumps({"error": f"Unknown tool: {name}"}), []

        query = arguments.get("query", "").strip()
        if not query:
            return json.dumps({"error": "Empty query"}), []

        near_user = bool(arguments.get("near_user", False))
        bias = user_location if (near_user and user_location) else None

        try:
            places = await self._maps.search_text(query, location_bias=bias)
        except Exception as exc:  # noqa: BLE001 — surface to LLM as tool error
            logger.exception("Tool execution failed")
            return json.dumps({"error": f"Search failed: {exc}"}), []

        # Compact summary back to the LLM — no need to include URLs in the prompt
        summary = [
            {
                "name": p.name,
                "address": p.address,
                "rating": p.rating,
                "ratings_count": p.user_ratings_total,
            }
            for p in places
        ]
        return json.dumps({"results": summary, "count": len(summary)}), places

    async def chat(
        self,
        user_message: str,
        history: List[ChatMessage],
        user_location: Optional[UserLocation] = None,
    ) -> Tuple[str, List[Place]]:
        # Build the message list
        messages: List[Dict[str, Any]] = [{"role": "system", "content": SYSTEM_PROMPT}]
        if user_location:
            messages.append({
                "role": "system",
                "content": (
                    f"User's current location is approximately "
                    f"lat={user_location.lat}, lng={user_location.lng}."
                ),
            })
        for m in history:
            messages.append({"role": m.role, "content": m.content})
        messages.append({"role": "user", "content": user_message})

        accumulated_places: List[Place] = []
        seen_place_ids = set()

        for iteration in range(MAX_TOOL_ITERATIONS):
            data = await self._ollama_chat(messages)
            msg = data.get("message", {})
            tool_calls = msg.get("tool_calls") or []

            if not tool_calls:
                # Model produced final reply
                reply = (msg.get("content") or "").strip()
                if not reply:
                    reply = "Sorry, I couldn't process that request."
                return reply, accumulated_places

            # Append the assistant turn that contains the tool calls
            messages.append({
                "role": "assistant",
                "content": msg.get("content", ""),
                "tool_calls": tool_calls,
            })

            # Execute each tool call
            for tc in tool_calls:
                fn = tc.get("function", {})
                name = fn.get("name", "")
                # Ollama returns `arguments` as a dict already (not JSON string)
                args = fn.get("arguments", {}) or {}
                if isinstance(args, str):
                    try:
                        args = json.loads(args)
                    except json.JSONDecodeError:
                        args = {}

                tool_json, places = await self._execute_tool_call(
                    name, args, user_location
                )
                for p in places:
                    if p.place_id not in seen_place_ids:
                        seen_place_ids.add(p.place_id)
                        accumulated_places.append(p)

                messages.append({
                    "role": "tool",
                    "content": tool_json,
                })

        # Hit the iteration cap — return whatever we have
        logger.warning("Hit MAX_TOOL_ITERATIONS=%d", MAX_TOOL_ITERATIONS)
        return (
            "I found some results but ran out of steps to summarize them. "
            "Please check the map on the side.",
            accumulated_places,
        )


_llm_service: Optional[LLMService] = None


def get_llm_service() -> LLMService:
    global _llm_service
    if _llm_service is None:
        _llm_service = LLMService()
    return _llm_service
