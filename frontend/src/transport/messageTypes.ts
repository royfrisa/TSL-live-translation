/**
 * TypeScript mirror of the version 1.0 landmark streaming contract
 * (backend/app/schemas/landmark_stream.py).
 *
 * Keep both sides in sync; the shared JSON fixtures under tests/fixtures are
 * validated by both test suites to detect drift.
 */

export const STREAM_SCHEMA_VERSION = "1.0" as const;

export const CONTRACT_LIMITS = {
  maxHands: 2,
  handLandmarkCount: 21,
  poseLandmarkCount: 33,
  maxFaceLandmarks: 478,
  maxBlendshapes: 100,
  minStreamIdLength: 8,
  maxStreamIdLength: 64,
  streamIdPattern: /^[A-Za-z0-9_-]+$/,
  maxVideoDimension: 8192,
} as const;

/** A single landmark. `landmarks` are normalized, `world_landmarks` metric. */
export interface LandmarkPoint {
  x: number;
  y: number;
  z: number;
  visibility: number | null;
  presence: number | null;
}

export interface HandednessInfo {
  label: string | null;
  score: number | null;
}

export interface HandLandmarks {
  handedness: HandednessInfo;
  landmarks: LandmarkPoint[];
  world_landmarks: LandmarkPoint[] | null;
}

export interface PoseLandmarks {
  landmarks: LandmarkPoint[];
  world_landmarks: LandmarkPoint[] | null;
}

export interface BlendshapeCategory {
  category_name: string;
  score: number;
}

export interface FaceLandmarks {
  landmarks: LandmarkPoint[] | null;
  blendshapes: BlendshapeCategory[];
}

export interface VideoDimensions {
  width: number;
  height: number;
}

export interface DetectionMetadata {
  hand_count: number;
  pose_detected: boolean;
  face_detected: boolean;
}

/** Client -> server: one landmark frame. */
export interface LandmarkFrameMessage {
  schema_version: typeof STREAM_SCHEMA_VERSION;
  type: "landmark_frame";
  stream_id: string;
  sequence: number;
  captured_at_ms: number;
  video: VideoDimensions;
  detection: DetectionMetadata;
  hands: HandLandmarks[];
  pose: PoseLandmarks | null;
  face: FaceLandmarks | null;
}

export type AckStatus = "accepted" | "duplicate" | "out_of_order";

/** Server -> client: receipt only. Never a sign prediction. */
export interface FrameAckMessage {
  schema_version: typeof STREAM_SCHEMA_VERSION;
  type: "frame_ack";
  stream_id: string;
  acknowledged_sequence: number;
  status: AckStatus;
  received_at_ms: number;
}

export type StreamErrorCode =
  | "invalid_json"
  | "invalid_message"
  | "unsupported_schema_version"
  | "payload_too_large"
  | "unsupported_frame"
  | "internal_error";

export interface ValidationIssue {
  loc: Array<string | number>;
  msg: string;
  type: string;
}

/** Server -> client: a rejected message. */
export interface StreamErrorMessage {
  schema_version: typeof STREAM_SCHEMA_VERSION;
  type: "error";
  stream_id: string | null;
  code: StreamErrorCode;
  message: string;
  details: ValidationIssue[];
}

export type PredictionStatus =
  | "recognized"
  | "uncertain"
  | "no_sign_detected"
  | "model_not_configured"
  | "invalid_input";

/**
 * Server -> client: a separate event from the frame ack, carrying the result of
 * one landmark window. No Thai/English translation is included yet.
 */
export interface SignPredictionMessage {
  schema_version: typeof STREAM_SCHEMA_VERSION;
  type: "sign_prediction";
  stream_id: string;
  window_id: number;
  sequence_start: number;
  sequence_end: number;
  status: PredictionStatus;
  gloss_id: string | null;
  confidence: number | null;
  model_version: string | null;
  latency_ms: number | null;
  /** True for the mock provider: never real TSL recognition. */
  is_mock: boolean;
}

export type ServerMessage =
  | FrameAckMessage
  | StreamErrorMessage
  | SignPredictionMessage
  | CaptionUpdateMessage;

export type CaptionStatus =
  | "caption_ready"
  | "partial_translation"
  | "unknown_gloss"
  | "translation_unavailable"
  | "review_required";

/**
 * Server -> client: reviewed bilingual display mapping derived from one
 * prediction. `caption_ready` is complete; `partial_translation` is retained
 * for backward compatibility with legacy events (the Step 10 resolver no
 * longer emits per-gloss concatenation) and is never a complete translation.
 * Other statuses carry no caption text.
 */
export interface CaptionUpdateMessage {
  schema_version: typeof STREAM_SCHEMA_VERSION;
  type: "caption_update";
  stream_id: string;
  window_id: number;
  gloss_id: string | null;
  gloss_sequence?: string[] | null;
  thai_caption: string | null;
  english_caption: string | null;
  caption_status: CaptionStatus;
  vocabulary_version: string;
  model_version: string | null;
  confidence: number | null;
  prediction_timestamp_ms: number | null;
  sequence_start?: number | null;
  sequence_end?: number | null;
  is_mock: boolean;
  usage_note: string | null;
}
