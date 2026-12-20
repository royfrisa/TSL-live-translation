"""WebSocket endpoint that receives browser landmark packets.

The wire contract is intentionally unchanged (``schema_version`` 0.1); this
module only hardens framing, validation, and error handling around it.
"""

from __future__ import annotations

import json
import logging
from typing import Any, Literal

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from pydantic import ValidationError

from app.schemas.landmarks import (
    LandmarkPacket,
    PredictionResponse,
    WebSocketErrorResponse,
)
from app.services.inference_service import predict

logger = logging.getLogger(__name__)

router = APIRouter()


def _validation_details(exc: ValidationError) -> list[dict[str, Any]]:
    """Return JSON-safe validation issues without raw input values."""

    return [
        {
            "loc": list(error.get("loc", ())),
            "msg": str(error.get("msg", "")),
            "type": str(error.get("type", "")),
        }
        for error in exc.errors(include_input=False, include_url=False, include_context=False)
    ]


async def _send_error(
    websocket: WebSocket,
    status: Literal["invalid_packet", "internal_error"],
    message: str,
    detail: list[dict[str, Any]] | None = None,
) -> None:
    error = WebSocketErrorResponse(status=status, message=message, detail=detail or [])
    await websocket.send_json(error.model_dump())


def _decode_payload(message: dict[str, Any]) -> tuple[Any, str | None]:
    """Extract a JSON payload from a text frame.

    Returns ``(payload, None)`` on success or ``(None, reason)`` when the
    frame cannot be decoded.
    """

    text = message.get("text")
    if text is None:
        if message.get("bytes") is not None:
            return None, "Binary frames are not supported. Send a JSON text frame."
        return None, "Unsupported WebSocket frame."

    try:
        return json.loads(text), None
    except (json.JSONDecodeError, ValueError):
        return None, "Message must be valid JSON."


@router.websocket("/ws/landmarks")
async def landmark_stream(websocket: WebSocket) -> None:
    await websocket.accept()
    try:
        while True:
            message = await websocket.receive()
            if message["type"] == "websocket.disconnect":
                break

            payload, decode_error = _decode_payload(message)
            if decode_error is not None:
                await _send_error(websocket, "invalid_packet", decode_error)
                continue

            try:
                packet = LandmarkPacket.model_validate(payload)
            except ValidationError as exc:
                await _send_error(
                    websocket,
                    "invalid_packet",
                    "Landmark packet failed validation.",
                    _validation_details(exc),
                )
                continue

            try:
                if packet.tracking.hand_count == 0:
                    response = PredictionResponse(status="no_sign_detected")
                else:
                    # TODO (Developer 1): supply a trained model adapter.
                    # TODO (Developer 2): pass buffered landmark sequences instead
                    # of a single frame once the sequence schema is agreed.
                    response = predict(packet.landmarks)
            except Exception:
                # A failing adapter must not tear down the stream.
                logger.exception(
                    "Failed to process landmark packet (session=%s frame=%s)",
                    packet.session_id,
                    packet.frame_index,
                )
                await _send_error(
                    websocket,
                    "internal_error",
                    "Failed to process landmark packet.",
                )
                continue

            await websocket.send_json(response.model_dump())
    except WebSocketDisconnect:
        return
    except RuntimeError:
        # Sending to a socket that closed between receive and send raises this.
        logger.debug("WebSocket closed while sending a response")
        return
