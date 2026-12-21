/**
 * Maps the internal LandmarkFrame (MediaPipe output) to the wire contract.
 *
 * Privacy rules:
 * - Only structured landmarks are sent, never video.
 * - Face landmarks/blendshapes are included only when the user has explicitly
 *   opted in; otherwise the face is omitted entirely (and face_detected is
 *   false, because detection metadata describes the transmitted payload).
 * - Face landmarks themselves are excluded by default; blendshapes are enough
 *   for facial-grammar research and are far smaller.
 */

import type { LandmarkFrame } from "../mediapipe/types";
import {
  STREAM_SCHEMA_VERSION,
  type HandLandmarks,
  type LandmarkFrameMessage,
  type LandmarkPoint,
} from "./messageTypes";

export interface FrameMappingOptions {
  streamId: string;
  sequence: number;
  /** Explicit user consent for transmitting face-derived data. */
  shareFaceData: boolean;
  /** Include the full 478-point face mesh (large); off by default. */
  includeFaceLandmarks?: boolean;
  /** Injectable capture time for deterministic tests. */
  capturedAtMs?: number;
}

function toWirePoint(point: { x: number; y: number; z: number; visibility: number | null; presence: number | null }): LandmarkPoint {
  return {
    x: point.x,
    y: point.y,
    z: point.z,
    visibility: point.visibility ?? null,
    presence: point.presence ?? null,
  };
}

function toWireHand(hand: LandmarkFrame["hands"][number]): HandLandmarks {
  return {
    handedness: {
      label: hand.handedness.label,
      score: hand.handedness.score,
    },
    landmarks: hand.landmarks.map(toWirePoint),
    world_landmarks: hand.worldLandmarks?.map(toWirePoint) ?? null,
  };
}

/** Frames without any detection carry no useful information. */
export function isFrameEligible(frame: LandmarkFrame, shareFaceData: boolean): boolean {
  return (
    frame.detection.handCount > 0 ||
    frame.detection.poseDetected ||
    (shareFaceData && frame.detection.faceDetected)
  );
}

function captureTimestamp(frame: LandmarkFrame): number {
  const timeOrigin = typeof performance !== "undefined" ? performance.timeOrigin : undefined;
  if (typeof timeOrigin === "number" && Number.isFinite(timeOrigin)) {
    return Math.round(timeOrigin + frame.timestampMs);
  }
  return Date.now();
}

export function mapLandmarkFrame(
  frame: LandmarkFrame,
  options: FrameMappingOptions,
): LandmarkFrameMessage | null {
  if (!isFrameEligible(frame, options.shareFaceData)) return null;

  const shareFace = options.shareFaceData && frame.face !== null;
  return {
    schema_version: STREAM_SCHEMA_VERSION,
    type: "landmark_frame",
    stream_id: options.streamId,
    sequence: options.sequence,
    captured_at_ms: options.capturedAtMs ?? captureTimestamp(frame),
    video: { width: frame.video.width, height: frame.video.height },
    detection: {
      hand_count: frame.hands.length,
      pose_detected: frame.pose !== null,
      face_detected: shareFace,
    },
    hands: frame.hands.map(toWireHand),
    pose: frame.pose
      ? {
          landmarks: frame.pose.landmarks.map(toWirePoint),
          world_landmarks: frame.pose.worldLandmarks?.map(toWirePoint) ?? null,
        }
      : null,
    face:
      shareFace && frame.face
        ? {
            landmarks: options.includeFaceLandmarks
              ? frame.face.landmarks.map(toWirePoint)
              : null,
            blendshapes: frame.face.blendshapes.map((category) => ({
              category_name: category.categoryName,
              score: category.score,
            })),
          }
        : null,
  };
}
