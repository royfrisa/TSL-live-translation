/**
 * Convert MediaPipe task results into the internal, versioned landmark model.
 *
 * Rules:
 * - Normalized and world coordinates are kept in separate fields.
 * - visibility/presence are null when the model does not provide them.
 * - Handedness labels/scores are copied as reported, never inferred.
 * - An entity whose landmark array is incomplete or non-finite is dropped
 *   entirely (rather than shifting indices or inventing values).
 */

import type {
  FaceLandmarkerResult,
  HandLandmarkerResult,
  Landmark as MediaPipeLandmark,
  NormalizedLandmark as MediaPipeNormalizedLandmark,
  PoseLandmarkerResult,
} from "@mediapipe/tasks-vision";

import {
  LANDMARK_SCHEMA_VERSION,
  type BlendshapeCategory,
  type FaceLandmarkResult,
  type HandLandmarkResult,
  type HandednessInfo,
  type LandmarkFrame,
  type LandmarkModel,
  type NormalizedLandmark,
  type PoseLandmarkResult,
  type WorldLandmark,
} from "./types";

function isFiniteNumber(value: unknown): value is number {
  return typeof value === "number" && Number.isFinite(value);
}

function confidenceOrNull(value: unknown): number | null {
  return isFiniteNumber(value) ? value : null;
}

function hasValidCoordinates(landmark: { x?: unknown; y?: unknown; z?: unknown }): boolean {
  return isFiniteNumber(landmark.x) && isFiniteNumber(landmark.y) && isFiniteNumber(landmark.z);
}

export function toNormalizedLandmark(
  landmark: MediaPipeNormalizedLandmark,
): NormalizedLandmark | null {
  if (!hasValidCoordinates(landmark)) return null;
  return {
    x: landmark.x,
    y: landmark.y,
    z: landmark.z,
    visibility: confidenceOrNull(landmark.visibility),
    presence: confidenceOrNull(landmark.presence),
  };
}

export function toWorldLandmark(landmark: MediaPipeLandmark): WorldLandmark | null {
  if (!hasValidCoordinates(landmark)) return null;
  return {
    x: landmark.x,
    y: landmark.y,
    z: landmark.z,
    visibility: confidenceOrNull(landmark.visibility),
    presence: confidenceOrNull(landmark.presence),
  };
}

function convertLandmarkList(
  landmarks: readonly MediaPipeNormalizedLandmark[],
): NormalizedLandmark[] | null {
  if (landmarks.length === 0) return null;
  const converted: NormalizedLandmark[] = [];
  for (const landmark of landmarks) {
    const next = toNormalizedLandmark(landmark);
    if (!next) return null; // incomplete hand/pose/face: drop the whole entity
    converted.push(next);
  }
  return converted;
}

function convertWorldLandmarkList(
  landmarks: readonly MediaPipeLandmark[] | undefined | null,
): WorldLandmark[] | null {
  if (!landmarks || landmarks.length === 0) return null;
  const converted: WorldLandmark[] = [];
  for (const landmark of landmarks) {
    const next = toWorldLandmark(landmark);
    if (!next) return null;
    converted.push(next);
  }
  return converted;
}

function toHandednessInfo(
  categories:
    | Array<{ categoryName?: string; score?: number }>
    | undefined,
): HandednessInfo {
  const top = categories?.[0];
  if (!top) return { label: null, score: null };
  const label = typeof top.categoryName === "string" && top.categoryName.length > 0 ? top.categoryName : null;
  return { label, score: confidenceOrNull(top.score) };
}

export function convertHandResult(result: HandLandmarkerResult): HandLandmarkResult[] {
  const handedness = result.handedness ?? result.handednesses ?? [];
  const hands: HandLandmarkResult[] = [];

  result.landmarks.forEach((landmarks, index) => {
    const converted = convertLandmarkList(landmarks);
    if (!converted) return;
    hands.push({
      handedness: toHandednessInfo(handedness[index]),
      landmarks: converted,
      worldLandmarks: convertWorldLandmarkList(result.worldLandmarks?.[index]),
    });
  });

  return hands;
}

export function convertPoseResult(
  result: PoseLandmarkerResult | null | undefined,
): PoseLandmarkResult | null {
  const landmarks = result?.landmarks?.[0];
  if (!landmarks) return null;
  const converted = convertLandmarkList(landmarks);
  if (!converted) return null;
  return {
    landmarks: converted,
    worldLandmarks: convertWorldLandmarkList(result.worldLandmarks?.[0]),
  };
}

function convertBlendshapes(result: FaceLandmarkerResult): BlendshapeCategory[] {
  const categories = result.faceBlendshapes?.[0]?.categories ?? [];
  return categories
    .filter(
      (category): category is typeof category & { categoryName: string; score: number } =>
        typeof category.categoryName === "string" && isFiniteNumber(category.score),
    )
    .map((category) => ({ categoryName: category.categoryName, score: category.score }));
}

export function convertFaceResult(
  result: FaceLandmarkerResult | null | undefined,
): FaceLandmarkResult | null {
  const landmarks = result?.faceLandmarks?.[0];
  if (!landmarks) return null;
  const converted = convertLandmarkList(landmarks);
  if (!converted) return null;

  const matrix = result?.facialTransformationMatrixes?.[0]?.data;
  return {
    landmarks: converted,
    blendshapes: result ? convertBlendshapes(result) : [],
    transformationMatrix: Array.isArray(matrix) && matrix.every(isFiniteNumber) ? [...matrix] : null,
  };
}

export interface BuildLandmarkFrameInput {
  frameId: number;
  timestampMs: number;
  videoWidth: number;
  videoHeight: number;
  handResult?: HandLandmarkerResult | null;
  poseResult?: PoseLandmarkerResult | null;
  faceResult?: FaceLandmarkerResult | null;
  latencyMs: number;
  activeModels: LandmarkModel[];
}

export function buildLandmarkFrame(input: BuildLandmarkFrameInput): LandmarkFrame {
  const hands = input.handResult ? convertHandResult(input.handResult) : [];
  const pose = convertPoseResult(input.poseResult);
  const face = convertFaceResult(input.faceResult);

  return {
    schemaVersion: LANDMARK_SCHEMA_VERSION,
    frameId: input.frameId,
    timestampMs: input.timestampMs,
    video: { width: input.videoWidth, height: input.videoHeight },
    hands,
    pose,
    face,
    detection: {
      handCount: hands.length,
      poseDetected: pose !== null,
      faceDetected: face !== null,
    },
    latencyMs: input.latencyMs,
    activeModels: [...input.activeModels],
  };
}

/** Structural validation for the internal frame model (used in tests/debug). */
export function isLandmarkFrame(value: unknown): value is LandmarkFrame {
  if (typeof value !== "object" || value === null) return false;
  const frame = value as Partial<LandmarkFrame>;
  if (frame.schemaVersion !== LANDMARK_SCHEMA_VERSION) return false;
  if (!isFiniteNumber(frame.frameId) || !isFiniteNumber(frame.timestampMs)) return false;
  if (!frame.video || !isFiniteNumber(frame.video.width) || !isFiniteNumber(frame.video.height)) return false;
  if (!Array.isArray(frame.hands) || !Array.isArray(frame.activeModels)) return false;
  if (!frame.detection || frame.detection.handCount !== frame.hands.length) return false;
  return frame.hands.every(
    (hand) =>
      Array.isArray(hand.landmarks) &&
      hand.landmarks.every(
        (landmark) =>
          isFiniteNumber(landmark.x) && isFiniteNumber(landmark.y) && isFiniteNumber(landmark.z),
      ),
  );
}
