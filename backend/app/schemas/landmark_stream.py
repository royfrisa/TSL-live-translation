"""Version 1.0 landmark streaming contract (shared with the browser client).

This is the canonical wire contract, mirrored in
``frontend/src/transport/messageTypes.ts``. The legacy ``0.1`` packet remains
temporarily supported; see ``docs/adr/0001-landmark-streaming-protocol.md``.

Coordinate spaces are preserved as separate fields: ``landmarks`` are image
normalized (x/y relative to the frame) and ``world_landmarks`` are metric 3D
coordinates in the model's space. They are never converted into each other.
Missing confidence values are ``null``, never invented.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

SCHEMA_VERSION = "1.0"
MAX_HANDS = 2
HAND_LANDMARK_COUNT = 21
POSE_LANDMARK_COUNT = 33
MAX_FACE_LANDMARKS = 478
MAX_BLENDSHAPES = 100
MIN_STREAM_ID_LENGTH = 8
MAX_STREAM_ID_LENGTH = 64


class StrictModel(BaseModel):
    """Base model that rejects unknown fields and non-finite floats."""

    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class LandmarkPoint(StrictModel):
    """A single landmark. x/y/z are required; confidence fields are optional."""

    x: float
    y: float
    z: float
    visibility: float | None = Field(default=None, ge=0.0, le=1.0)
    presence: float | None = Field(default=None, ge=0.0, le=1.0)


class HandednessInfo(StrictModel):
    label: str | None = Field(default=None, max_length=32)
    score: float | None = Field(default=None, ge=0.0, le=1.0)


class HandLandmarks(StrictModel):
    handedness: HandednessInfo = Field(default_factory=HandednessInfo)
    landmarks: list[LandmarkPoint] = Field(
        min_length=HAND_LANDMARK_COUNT, max_length=HAND_LANDMARK_COUNT
    )
    world_landmarks: list[LandmarkPoint] | None = Field(
        default=None, min_length=HAND_LANDMARK_COUNT, max_length=HAND_LANDMARK_COUNT
    )


class PoseLandmarks(StrictModel):
    landmarks: list[LandmarkPoint] = Field(
        min_length=POSE_LANDMARK_COUNT, max_length=POSE_LANDMARK_COUNT
    )
    world_landmarks: list[LandmarkPoint] | None = Field(
        default=None, min_length=POSE_LANDMARK_COUNT, max_length=POSE_LANDMARK_COUNT
    )


class BlendshapeCategory(StrictModel):
    category_name: str = Field(min_length=1, max_length=64)
    score: float = Field(ge=0.0, le=1.0)


class FaceLandmarks(StrictModel):
    """Optional face data. Transmission requires explicit user consent."""

    landmarks: list[LandmarkPoint] | None = Field(
        default=None, min_length=1, max_length=MAX_FACE_LANDMARKS
    )
    blendshapes: list[BlendshapeCategory] = Field(
        default_factory=list, max_length=MAX_BLENDSHAPES
    )


class VideoDimensions(StrictModel):
    width: int = Field(gt=0, le=8192)
    height: int = Field(gt=0, le=8192)


class DetectionMetadata(StrictModel):
    hand_count: int = Field(ge=0, le=MAX_HANDS)
    pose_detected: bool
    face_detected: bool


class LandmarkFrameMessage(StrictModel):
    """Client -> server: one extracted landmark frame."""

    schema_version: Literal["1.0"]
    type: Literal["landmark_frame"]
    stream_id: str = Field(
        min_length=MIN_STREAM_ID_LENGTH,
        max_length=MAX_STREAM_ID_LENGTH,
        pattern=r"^[A-Za-z0-9_-]+$",
    )
    sequence: int = Field(ge=0)
    captured_at_ms: int = Field(ge=0)
    video: VideoDimensions
    detection: DetectionMetadata
    hands: list[HandLandmarks] = Field(default_factory=list, max_length=MAX_HANDS)
    pose: PoseLandmarks | None = None
    face: FaceLandmarks | None = None

    @model_validator(mode="after")
    def _consistent_detection(self) -> "LandmarkFrameMessage":
        if self.detection.hand_count != len(self.hands):
            raise ValueError("detection.hand_count must match the number of hands")
        if self.detection.pose_detected != (self.pose is not None):
            raise ValueError("detection.pose_detected must match whether pose is present")
        if self.detection.face_detected != (self.face is not None):
            raise ValueError("detection.face_detected must match whether face is present")
        return self


AckStatus = Literal["accepted", "duplicate", "out_of_order"]


class FrameAck(StrictModel):
    """Server -> client: receipt of a validated frame (never a prediction)."""

    schema_version: Literal["1.0"] = "1.0"
    type: Literal["frame_ack"] = "frame_ack"
    stream_id: str
    acknowledged_sequence: int = Field(ge=0)
    status: AckStatus
    received_at_ms: int = Field(ge=0)


ErrorCode = Literal[
    "invalid_json",
    "invalid_message",
    "unsupported_schema_version",
    "payload_too_large",
    "unsupported_frame",
    "internal_error",
]


class ValidationIssue(StrictModel):
    loc: list[str | int]
    msg: str
    type: str


class StreamError(StrictModel):
    """Server -> client: a rejected message. The connection may stay open."""

    schema_version: Literal["1.0"] = "1.0"
    type: Literal["error"] = "error"
    stream_id: str | None = None
    code: ErrorCode
    message: str
    details: list[ValidationIssue] = Field(default_factory=list)
