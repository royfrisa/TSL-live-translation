/**
 * Runtime validation for the 1.0 landmark streaming contract.
 *
 * Mirrors the Pydantic models (strict keys, finite numbers, ranges, landmark
 * counts, detection consistency) so the browser never sends or trusts a
 * message the backend would reject.
 */

import {
  CONTRACT_LIMITS,
  STREAM_SCHEMA_VERSION,
  type CaptionUpdateMessage,
  type FrameAckMessage,
  type LandmarkFrameMessage,
  type LandmarkPoint,
  type ServerMessage,
  type SignPredictionMessage,
  type StreamErrorCode,
  type StreamErrorMessage,
} from "./messageTypes";

export type ValidationResult<T> =
  | { ok: true; value: T }
  | { ok: false; issues: string[] };

const ACK_STATUSES = new Set(["accepted", "duplicate", "out_of_order"]);
const PREDICTION_STATUSES = new Set([
  "recognized",
  "uncertain",
  "no_sign_detected",
  "model_not_configured",
  "invalid_input",
]);
const CAPTION_STATUSES = new Set([
  "caption_ready",
  "partial_translation",
  "unknown_gloss",
  "translation_unavailable",
  "review_required",
]);
const ERROR_CODES = new Set<StreamErrorCode>([
  "invalid_json",
  "invalid_message",
  "unsupported_schema_version",
  "payload_too_large",
  "unsupported_frame",
  "internal_error",
]);

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function isFiniteNumber(value: unknown): value is number {
  return typeof value === "number" && Number.isFinite(value);
}

function isNonNegativeInteger(value: unknown): value is number {
  return typeof value === "number" && Number.isInteger(value) && value >= 0;
}

/** Confidence values are optional; null/undefined are treated as absent. */
function isConfidenceOrNull(value: unknown): boolean {
  if (value === null || value === undefined) return true;
  return isFiniteNumber(value) && value >= 0 && value <= 1;
}

function hasOnlyKeys(record: Record<string, unknown>, allowed: readonly string[]): boolean {
  return Object.keys(record).every((key) => allowed.includes(key));
}

export function isValidLandmarkPoint(value: unknown): value is LandmarkPoint {
  if (!isRecord(value)) return false;
  if (!hasOnlyKeys(value, ["x", "y", "z", "visibility", "presence"])) return false;
  return (
    isFiniteNumber(value.x) &&
    isFiniteNumber(value.y) &&
    isFiniteNumber(value.z) &&
    isConfidenceOrNull(value.visibility) &&
    isConfidenceOrNull(value.presence)
  );
}

function isValidLandmarkList(value: unknown, options: { exact?: number; max?: number }): boolean {
  if (!Array.isArray(value)) return false;
  if (!value.every(isValidLandmarkPoint)) return false;
  if (options.exact !== undefined) return value.length === options.exact;
  if (options.max !== undefined) return value.length >= 1 && value.length <= options.max;
  return true;
}

function isValidOptionalLandmarkList(value: unknown, exact: number): boolean {
  if (value === null || value === undefined) return true;
  return isValidLandmarkList(value, { exact });
}

function isValidStreamId(value: unknown): value is string {
  return (
    typeof value === "string" &&
    value.length >= CONTRACT_LIMITS.minStreamIdLength &&
    value.length <= CONTRACT_LIMITS.maxStreamIdLength &&
    CONTRACT_LIMITS.streamIdPattern.test(value)
  );
}

export function validateLandmarkFrameMessage(
  value: unknown,
): ValidationResult<LandmarkFrameMessage> {
  const issues: string[] = [];

  if (!isRecord(value)) return { ok: false, issues: ["message must be an object"] };
  if (
    !hasOnlyKeys(value, [
      "schema_version",
      "type",
      "stream_id",
      "sequence",
      "captured_at_ms",
      "video",
      "detection",
      "hands",
      "pose",
      "face",
    ])
  ) {
    issues.push("unexpected field");
  }

  if (value.schema_version !== STREAM_SCHEMA_VERSION) issues.push("schema_version");
  if (value.type !== "landmark_frame") issues.push("type");
  if (!isValidStreamId(value.stream_id)) issues.push("stream_id");
  if (!isNonNegativeInteger(value.sequence)) issues.push("sequence");
  if (!isNonNegativeInteger(value.captured_at_ms)) issues.push("captured_at_ms");

  const video = value.video;
  if (
    !isRecord(video) ||
    !hasOnlyKeys(video, ["width", "height"]) ||
    !isNonNegativeInteger(video.width) ||
    !isNonNegativeInteger(video.height) ||
    video.width < 1 ||
    video.height < 1 ||
    video.width > CONTRACT_LIMITS.maxVideoDimension ||
    video.height > CONTRACT_LIMITS.maxVideoDimension
  ) {
    issues.push("video");
  }

  const hands = value.hands;
  if (!Array.isArray(hands) || hands.length > CONTRACT_LIMITS.maxHands) {
    issues.push("hands");
  } else {
    hands.forEach((hand, index) => {
      if (!isRecord(hand) || !hasOnlyKeys(hand, ["handedness", "landmarks", "world_landmarks"])) {
        issues.push(`hands[${index}]`);
        return;
      }
      const handedness = hand.handedness;
      if (
        handedness !== undefined &&
        (!isRecord(handedness) ||
          !hasOnlyKeys(handedness, ["label", "score"]) ||
          (handedness.label !== null &&
            handedness.label !== undefined &&
            (typeof handedness.label !== "string" || handedness.label.length > 32)) ||
          !isConfidenceOrNull(handedness.score))
      ) {
        issues.push(`hands[${index}].handedness`);
      }
      if (!isValidLandmarkList(hand.landmarks, { exact: CONTRACT_LIMITS.handLandmarkCount })) {
        issues.push(`hands[${index}].landmarks`);
      }
      if (
        !isValidOptionalLandmarkList(hand.world_landmarks, CONTRACT_LIMITS.handLandmarkCount)
      ) {
        issues.push(`hands[${index}].world_landmarks`);
      }
    });
  }

  const pose = value.pose;
  if (pose !== null && pose !== undefined) {
    if (
      !isRecord(pose) ||
      !hasOnlyKeys(pose, ["landmarks", "world_landmarks"]) ||
      !isValidLandmarkList(pose.landmarks, { exact: CONTRACT_LIMITS.poseLandmarkCount }) ||
      !isValidOptionalLandmarkList(pose.world_landmarks, CONTRACT_LIMITS.poseLandmarkCount)
    ) {
      issues.push("pose");
    }
  }

  const face = value.face;
  if (face !== null && face !== undefined) {
    if (!isRecord(face) || !hasOnlyKeys(face, ["landmarks", "blendshapes"])) {
      issues.push("face");
    } else {
      if (
        face.landmarks !== null &&
        face.landmarks !== undefined &&
        !isValidLandmarkList(face.landmarks, { max: CONTRACT_LIMITS.maxFaceLandmarks })
      ) {
        issues.push("face.landmarks");
      }
      if (
        !Array.isArray(face.blendshapes) ||
        face.blendshapes.length > CONTRACT_LIMITS.maxBlendshapes ||
        !face.blendshapes.every(
          (category) =>
            isRecord(category) &&
            hasOnlyKeys(category, ["category_name", "score"]) &&
            typeof category.category_name === "string" &&
            category.category_name.length >= 1 &&
            category.category_name.length <= 64 &&
            isFiniteNumber(category.score) &&
            category.score >= 0 &&
            category.score <= 1,
        )
      ) {
        issues.push("face.blendshapes");
      }
    }
  }

  const detection = value.detection;
  if (!isRecord(detection) || !hasOnlyKeys(detection, ["hand_count", "pose_detected", "face_detected"])) {
    issues.push("detection");
  } else {
    if (
      !isNonNegativeInteger(detection.hand_count) ||
      detection.hand_count > CONTRACT_LIMITS.maxHands ||
      (Array.isArray(hands) && detection.hand_count !== hands.length)
    ) {
      issues.push("detection.hand_count");
    }
    if (typeof detection.pose_detected !== "boolean" || detection.pose_detected !== (pose !== null && pose !== undefined)) {
      issues.push("detection.pose_detected");
    }
    if (typeof detection.face_detected !== "boolean" || detection.face_detected !== (face !== null && face !== undefined)) {
      issues.push("detection.face_detected");
    }
  }

  if (issues.length > 0) return { ok: false, issues };
  return { ok: true, value: value as unknown as LandmarkFrameMessage };
}

export function validateFrameAck(value: unknown): ValidationResult<FrameAckMessage> {
  if (
    !isRecord(value) ||
    !hasOnlyKeys(value, [
      "schema_version",
      "type",
      "stream_id",
      "acknowledged_sequence",
      "status",
      "received_at_ms",
    ]) ||
    value.schema_version !== STREAM_SCHEMA_VERSION ||
    value.type !== "frame_ack" ||
    typeof value.stream_id !== "string" ||
    !isNonNegativeInteger(value.acknowledged_sequence) ||
    typeof value.status !== "string" ||
    !ACK_STATUSES.has(value.status) ||
    !isNonNegativeInteger(value.received_at_ms)
  ) {
    return { ok: false, issues: ["invalid frame_ack"] };
  }
  return { ok: true, value: value as unknown as FrameAckMessage };
}

export function validateStreamError(value: unknown): ValidationResult<StreamErrorMessage> {  if (
    !isRecord(value) ||
    !hasOnlyKeys(value, [
      "schema_version",
      "type",
      "stream_id",
      "code",
      "message",
      "details",
    ]) ||
    value.schema_version !== STREAM_SCHEMA_VERSION ||
    value.type !== "error" ||
    !(value.stream_id === null || typeof value.stream_id === "string") ||
    typeof value.code !== "string" ||
    !ERROR_CODES.has(value.code as StreamErrorCode) ||
    typeof value.message !== "string" ||
    value.message.length === 0 ||
    !Array.isArray(value.details)
  ) {
    return { ok: false, issues: ["invalid error message"] };
  }

  for (const detail of value.details) {
    if (
      !isRecord(detail) ||
      !hasOnlyKeys(detail, ["loc", "msg", "type"]) ||
      !Array.isArray(detail.loc) ||
      !detail.loc.every((part) => typeof part === "string" || typeof part === "number") ||
      typeof detail.msg !== "string" ||
      typeof detail.type !== "string"
    ) {
      return { ok: false, issues: ["invalid error detail"] };
    }
  }

  return { ok: true, value: value as unknown as StreamErrorMessage };
}

export function validateSignPrediction(value: unknown): ValidationResult<SignPredictionMessage> {
  if (
    !isRecord(value) ||
    !hasOnlyKeys(value, [
      "schema_version",
      "type",
      "stream_id",
      "window_id",
      "sequence_start",
      "sequence_end",
      "status",
      "gloss_id",
      "confidence",
      "model_version",
      "latency_ms",
      "is_mock",
    ]) ||
    value.schema_version !== STREAM_SCHEMA_VERSION ||
    value.type !== "sign_prediction" ||
    typeof value.stream_id !== "string" ||
    !isNonNegativeInteger(value.window_id) ||
    !isNonNegativeInteger(value.sequence_start) ||
    !isNonNegativeInteger(value.sequence_end) ||
    value.sequence_end < value.sequence_start ||
    typeof value.status !== "string" ||
    !PREDICTION_STATUSES.has(value.status) ||
    !(value.gloss_id === null || typeof value.gloss_id === "string") ||
    !isConfidenceOrNull(value.confidence) ||
    !(value.model_version === null || typeof value.model_version === "string") ||
    !(value.latency_ms === null || (isFiniteNumber(value.latency_ms) && value.latency_ms >= 0)) ||
    typeof value.is_mock !== "boolean"
  ) {
    return { ok: false, issues: ["invalid sign_prediction"] };
  }
  const isRecognition = value.status === "recognized" || value.status === "uncertain";
  if (isRecognition && !value.gloss_id) {
    return { ok: false, issues: ["recognized prediction requires gloss_id"] };
  }
  if (!isRecognition && value.gloss_id !== null) {
    return { ok: false, issues: ["non-recognition status must not include gloss_id"] };
  }
  return { ok: true, value: value as unknown as SignPredictionMessage };
}

function isValidGlossToken(value: unknown): value is string {
  if (typeof value !== "string") return false;
  if (value.length < 1 || value.length > 64 || value.trim() !== value) return false;
  for (const char of value) {
    const code = char.charCodeAt(0);
    if (code < 32 || code === 127) return false;
  }
  return true;
}

function isValidGlossSequence(value: unknown): boolean {
  if (value === null || value === undefined) return true;
  return (
    Array.isArray(value) &&
    value.length >= 1 &&
    value.length <= 32 &&
    value.every(isValidGlossToken)
  );
}

function isOptionalNonNegativeInteger(value: unknown): boolean {
  return value === null || value === undefined || isNonNegativeInteger(value);
}

function isOptionalNonEmptyCaption(value: unknown): boolean {
  return value === null || value === undefined || (typeof value === "string" && value.length > 0);
}

export function validateCaptionUpdate(value: unknown): ValidationResult<CaptionUpdateMessage> {
  if (
    !isRecord(value) ||
    !hasOnlyKeys(value, [
      "schema_version",
      "type",
      "stream_id",
      "window_id",
      "gloss_id",
      "gloss_sequence",
      "thai_caption",
      "english_caption",
      "caption_status",
      "vocabulary_version",
      "model_version",
      "confidence",
      "prediction_timestamp_ms",
      "sequence_start",
      "sequence_end",
      "is_mock",
      "usage_note",
    ]) ||
    value.schema_version !== STREAM_SCHEMA_VERSION ||
    value.type !== "caption_update" ||
    typeof value.stream_id !== "string" ||
    !isNonNegativeInteger(value.window_id) ||
    !(
      value.gloss_id === null ||
      value.gloss_id === undefined ||
      (typeof value.gloss_id === "string" &&
        value.gloss_id.length >= 1 &&
        value.gloss_id.length <= 64)
    ) ||
    !isValidGlossSequence(value.gloss_sequence) ||
    !isOptionalNonEmptyCaption(value.thai_caption) ||
    !isOptionalNonEmptyCaption(value.english_caption) ||
    typeof value.caption_status !== "string" ||
    !CAPTION_STATUSES.has(value.caption_status) ||
    typeof value.vocabulary_version !== "string" ||
    value.vocabulary_version.length === 0 ||
    !(value.model_version === null || typeof value.model_version === "string") ||
    !isConfidenceOrNull(value.confidence) ||
    !isOptionalNonNegativeInteger(value.prediction_timestamp_ms) ||
    !isOptionalNonNegativeInteger(value.sequence_start) ||
    !isOptionalNonNegativeInteger(value.sequence_end) ||
    typeof value.is_mock !== "boolean" ||
    !(value.usage_note === null || typeof value.usage_note === "string")
  ) {
    return { ok: false, issues: ["invalid caption_update"] };
  }

  if (
    typeof value.sequence_start === "number" &&
    typeof value.sequence_end === "number" &&
    value.sequence_end < value.sequence_start
  ) {
    return { ok: false, issues: ["sequence_end must be >= sequence_start"] };
  }

  const hasGloss =
    (typeof value.gloss_id === "string" && value.gloss_id.length > 0) ||
    (Array.isArray(value.gloss_sequence) && value.gloss_sequence.length > 0);
  const thai = typeof value.thai_caption === "string" && value.thai_caption.length > 0;
  const english =
    typeof value.english_caption === "string" && value.english_caption.length > 0;

  if (value.caption_status === "caption_ready") {
    if (!hasGloss || !thai || !english) {
      return { ok: false, issues: ["caption_ready requires a gloss and both captions"] };
    }
  } else if (value.caption_status === "partial_translation") {
    if (!hasGloss || (!thai && !english)) {
      return {
        ok: false,
        issues: ["partial_translation requires a gloss and at least one caption"],
      };
    }
  } else if (value.thai_caption !== null && value.thai_caption !== undefined) {
    return { ok: false, issues: ["only ready statuses may include caption text"] };
  } else if (value.english_caption !== null && value.english_caption !== undefined) {
    return { ok: false, issues: ["only ready statuses may include caption text"] };
  }

  return { ok: true, value: value as unknown as CaptionUpdateMessage };
}

export function validateServerMessage(value: unknown): ValidationResult<ServerMessage> {
  if (isRecord(value) && value.type === "frame_ack") return validateFrameAck(value);
  if (isRecord(value) && value.type === "error") return validateStreamError(value);
  if (isRecord(value) && value.type === "sign_prediction") return validateSignPrediction(value);
  if (isRecord(value) && value.type === "caption_update") return validateCaptionUpdate(value);
  return { ok: false, issues: ["unknown server message"] };
}

/** Parse and validate an incoming server message; null when malformed. */
export function parseServerMessage(raw: string): ServerMessage | null {
  let parsed: unknown;
  try {
    parsed = JSON.parse(raw);
  } catch {
    return null;
  }
  const result = validateServerMessage(parsed);
  return result.ok ? result.value : null;
}
