from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from pydantic import ValidationError

from app.schemas.landmarks import LandmarkPacket, PredictionResponse

router = APIRouter()


@router.websocket("/ws/landmarks")
async def landmark_stream(websocket: WebSocket) -> None:
    await websocket.accept()
    try:
        while True:
            payload = await websocket.receive_json()
            try:
                packet = LandmarkPacket.model_validate(payload)
            except ValidationError as exc:
                await websocket.send_json({
                    "schema_version": "0.1",
                    "type": "error",
                    "status": "invalid_packet",
                    "detail": exc.errors(include_input=False),
                })
                continue

            # TODO (Developer 2): pass packet.landmarks into the inference service.
            # TODO (Developer 1): provide a model adapter with a stable prediction contract.
            if packet.tracking.hand_count == 0:
                response = PredictionResponse(status="no_sign_detected")
            else:
                response = PredictionResponse(status="model_not_configured")

            await websocket.send_json(response.model_dump())
    except WebSocketDisconnect:
        return
