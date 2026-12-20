from typing import Any, Literal

from pydantic import BaseModel, Field


class TrackingStatus(BaseModel):
    hand_count: int = Field(default=0, ge=0, le=2)
    pose_detected: bool = False
    face_detected: bool = False


class LandmarkPacket(BaseModel):
    schema_version: Literal["0.1"]
    session_id: str = Field(min_length=1, max_length=128)
    frame_index: int = Field(ge=0)
    timestamp_ms: int = Field(ge=0)
    landmarks: dict[str, Any]
    tracking: TrackingStatus = Field(default_factory=TrackingStatus)


class PredictionResponse(BaseModel):
    schema_version: Literal["0.1"] = "0.1"
    type: Literal["prediction"] = "prediction"
    status: Literal["recognized", "uncertain", "no_sign_detected", "model_not_configured"]
    gloss_id: str | None = None
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    thai_caption: str | None = None
    english_caption: str | None = None
    model_version: str | None = None


class WebSocketErrorResponse(BaseModel):
    """Structured error sent over an open WebSocket; the connection stays open."""

    schema_version: Literal["0.1"] = "0.1"
    type: Literal["error"] = "error"
    status: Literal["invalid_packet", "internal_error"]
    message: str
    # Sanitized validation issues: loc, msg, type only (never raw input).
    detail: list[dict[str, Any]] = Field(default_factory=list)
