"""WebSocket landmark stream endpoint.

Protocol 1.0 (canonical): a ``landmark_frame`` is validated and answered with a
``frame_ack``. An acknowledgement only confirms receipt; it is never a sign
prediction and no ML inference runs here.

Legacy ``schema_version`` 0.1 packets are still accepted temporarily and keep
their previous ``PredictionResponse`` behavior. See
``docs/adr/0001-landmark-streaming-protocol.md`` for the migration decision.
"""

from __future__ import annotations

import json
import logging
import time
from collections import OrderedDict
from dataclasses import dataclass, field
from typing import Any, Literal
from uuid import uuid4

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from pydantic import ValidationError

from app.config import Settings
from app.schemas.landmark_stream import (
    AckStatus,
    ErrorCode,
    FrameAck,
    LandmarkFrameMessage,
    StreamError,
)
from app.schemas.landmarks import (
    LandmarkPacket,
    PredictionResponse,
    WebSocketErrorResponse,
)
from app.services.inference_service import predict

logger = logging.getLogger(__name__)

router = APIRouter()

LEGACY_SCHEMA_VERSION = "0.1"
STREAM_SCHEMA_VERSION = "1.0"
SUPPORTED_SCHEMA_VERSIONS = (STREAM_SCHEMA_VERSION, LEGACY_SCHEMA_VERSION)
MAX_TRACKED_CAPTION_KEYS = 64


@dataclass
class _StreamState:
    """Bounded per-connection state; discarded when the socket closes."""

    stream_id: str | None = None
    last_sequence: int | None = None
    # Bounded set of (stream_id, window_id) predictions that already produced
    # a caption event on this connection. Avoids duplicate caption events.
    caption_keys: OrderedDict[tuple[str, int], None] = field(default_factory=OrderedDict)

    def mark_caption_emitted(self, stream_id: str, window_id: int) -> bool:
        key = (stream_id, window_id)
        if key in self.caption_keys:
            return False
        self.caption_keys[key] = None
        while len(self.caption_keys) > MAX_TRACKED_CAPTION_KEYS:
            self.caption_keys.popitem(last=False)
        return True


def _now_ms() -> int:
    return int(time.time() * 1000)


def is_origin_allowed(origin: str | None, settings: Settings) -> bool:
    """Check the browser Origin against the configured CORS origin policy.

    A missing Origin is allowed only when ``ws_allow_missing_origin`` is set.
    This is not authentication: non-browser clients can spoof Origin.
    """

    if origin is None or not origin.strip():
        return settings.ws_allow_missing_origin
    normalized = origin.strip().rstrip("/").lower()
    return any(normalized == allowed.rstrip("/").lower() for allowed in settings.cors_origins)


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


def _stream_id_hint(payload: dict[str, Any]) -> str | None:
    """Echo a stream id only if it is a plausible, bounded string."""

    stream_id = payload.get("stream_id")
    if isinstance(stream_id, str) and 0 < len(stream_id) <= 64:
        return stream_id
    return None


async def _send_stream_error(
    websocket: WebSocket,
    code: ErrorCode,
    message: str,
    details: list[dict[str, Any]] | None = None,
    stream_id: str | None = None,
) -> None:
    error = StreamError(
        code=code,
        message=message,
        details=details or [],
        stream_id=stream_id,
    )
    await websocket.send_json(error.model_dump())


async def _send_legacy_error(
    websocket: WebSocket,
    status: Literal["invalid_packet", "internal_error"],
    message: str,
    detail: list[dict[str, Any]] | None = None,
) -> None:
    error = WebSocketErrorResponse(status=status, message=message, detail=detail or [])
    await websocket.send_json(error.model_dump())


def _ack_for(state: _StreamState, frame: LandmarkFrameMessage, received_at_ms: int) -> FrameAck:
    """Update per-stream sequence state and build the acknowledgement."""

    if state.stream_id != frame.stream_id:
        # A new stream on this connection restarts ordering.
        state.stream_id = frame.stream_id
        state.last_sequence = None
        state.caption_keys.clear()

    status: AckStatus
    if state.last_sequence is None:
        status = "accepted"
    elif frame.sequence == state.last_sequence:
        status = "duplicate"
    elif frame.sequence < state.last_sequence:
        status = "out_of_order"
    else:
        status = "accepted"

    if status == "accepted":
        state.last_sequence = frame.sequence

    acknowledged = (
        frame.sequence if status != "out_of_order" else (state.last_sequence or 0)
    )
    return FrameAck(
        stream_id=frame.stream_id,
        acknowledged_sequence=acknowledged,
        status=status,
        received_at_ms=received_at_ms,
    )


async def _handle_legacy_packet(websocket: WebSocket, payload: dict[str, Any]) -> None:
    """Temporary 0.1 compatibility path (unchanged behavior)."""

    try:
        packet = LandmarkPacket.model_validate(payload)
    except ValidationError as exc:
        await _send_legacy_error(
            websocket,
            "invalid_packet",
            "Landmark packet failed validation.",
            _validation_details(exc),
        )
        return

    try:
        if packet.tracking.hand_count == 0:
            response = PredictionResponse(status="no_sign_detected")
        else:
            response = predict(packet.landmarks)
    except Exception:
        logger.exception(
            "Failed to process legacy landmark packet (session=%s frame=%s)",
            packet.session_id,
            packet.frame_index,
        )
        await _send_legacy_error(websocket, "internal_error", "Failed to process landmark packet.")
        return

    await websocket.send_json(response.model_dump())


@router.websocket("/ws/landmarks")
async def landmark_stream(websocket: WebSocket) -> None:
    settings: Settings = websocket.app.state.settings

    # Origin is checked before accepting: unauthorized browsers get no socket.
    if not is_origin_allowed(websocket.headers.get("origin"), settings):
        await websocket.close(code=1008)
        return

    await websocket.accept()
    state = _StreamState()
    max_bytes = settings.ws_max_message_bytes
    connection_id = uuid4().hex
    inference_service = websocket.app.state.inference_service

    try:
        while True:
            message = await websocket.receive()
            if message["type"] == "websocket.disconnect":
                break

            text = message.get("text")
            binary = message.get("bytes")

            if text is None:
                if binary is not None and len(binary) > max_bytes:
                    await _send_stream_error(
                        websocket,
                        "payload_too_large",
                        "Message exceeds the configured size limit.",
                    )
                    await websocket.close(code=1009)
                    break
                await _send_stream_error(
                    websocket,
                    "unsupported_frame",
                    "Binary frames are not supported. Send a JSON text frame.",
                )
                continue

            # App-level size guard (uvicorn's ws_max_size is the memory-level one).
            if len(text.encode("utf-8")) > max_bytes:
                await _send_stream_error(
                    websocket,
                    "payload_too_large",
                    "Message exceeds the configured size limit.",
                )
                await websocket.close(code=1009)
                break

            try:
                payload = json.loads(text)
            except (json.JSONDecodeError, ValueError):
                await _send_stream_error(
                    websocket, "invalid_json", "Message must be valid JSON."
                )
                continue

            if not isinstance(payload, dict):
                await _send_stream_error(
                    websocket, "invalid_message", "Message must be a JSON object."
                )
                continue

            version = payload.get("schema_version")
            if version == LEGACY_SCHEMA_VERSION:
                await _handle_legacy_packet(websocket, payload)
                continue
            if version != STREAM_SCHEMA_VERSION:
                await _send_stream_error(
                    websocket,
                    "unsupported_schema_version",
                    "Unsupported schema_version. Supported versions: "
                    + ", ".join(SUPPORTED_SCHEMA_VERSIONS)
                    + ".",
                )
                continue

            try:
                frame = LandmarkFrameMessage.model_validate(payload)
            except ValidationError as exc:
                await _send_stream_error(
                    websocket,
                    "invalid_message",
                    "Landmark frame failed validation.",
                    _validation_details(exc),
                    stream_id=_stream_id_hint(payload),
                )
                continue

            ack = _ack_for(state, frame, received_at_ms=_now_ms())
            await websocket.send_json(ack.model_dump())

            # A prediction is a separate event from the acknowledgement.
            try:
                outcome = await inference_service.process_frame(
                    frame, connection_id=connection_id
                )
            except Exception:
                logger.exception("Inference service failed while processing a frame")
                outcome = None
            if outcome is not None and outcome.event is not None:
                await websocket.send_json(outcome.event.model_dump())
                try:
                    caption = websocket.app.state.caption_service.caption_for(
                        outcome.event, prediction_timestamp_ms=frame.captured_at_ms
                    )
                except Exception:
                    logger.exception("Caption generation failed")
                    caption = None
                if (
                    caption is not None
                    and state.mark_caption_emitted(
                        outcome.event.stream_id, outcome.event.window_id
                    )
                ):
                    await websocket.send_json(caption.model_dump())
    except WebSocketDisconnect:
        return
    except RuntimeError:
        logger.debug("WebSocket closed while sending a response")
        return
    finally:
        # Per-connection buffers are discarded; nothing is persisted.
        inference_service.close_connection(connection_id)
