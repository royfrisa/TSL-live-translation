/**
 * Internal landmark data model (versioned).
 *
 * This is the app's own representation, not the final backend/ML feature
 * contract. It deliberately keeps coordinate spaces and confidence values
 * separate:
 * - normalized landmarks: image-space, x/y in [0, 1] relative to the frame
 * - world landmarks: metric 3D coordinates in a model-defined space
 * - visibility / presence: null when the model does not provide them
 *
 * A future schema change must bump LANDMARK_SCHEMA_VERSION.
 */

export const LANDMARK_SCHEMA_VERSION = "tsl-landmarks-1" as const;

export type LandmarkModel = "hand" | "pose" | "face";

export type ModelStatus = "disabled" | "loading" | "ready" | "error";

/** Image-normalized landmark (x/y in [0, 1]). */
export interface NormalizedLandmark {
  x: number;
  y: number;
  z: number;
  visibility: number | null;
  presence: number | null;
}

/** Metric world landmark in the model's 3D space. */
export interface WorldLandmark {
  x: number;
  y: number;
  z: number;
  visibility: number | null;
  presence: number | null;
}

export interface HandednessInfo {
  /** "Left" / "Right" exactly as reported, or null if unavailable. */
  label: string | null;
  score: number | null;
}

export interface HandLandmarkResult {
  handedness: HandednessInfo;
  landmarks: NormalizedLandmark[];
  worldLandmarks: WorldLandmark[] | null;
}

export interface PoseLandmarkResult {
  landmarks: NormalizedLandmark[];
  worldLandmarks: WorldLandmark[] | null;
}

export interface BlendshapeCategory {
  categoryName: string;
  score: number;
}

export interface FaceLandmarkResult {
  landmarks: NormalizedLandmark[];
  blendshapes: BlendshapeCategory[];
  transformationMatrix: number[] | null;
}

export interface LandmarkFrame {
  schemaVersion: typeof LANDMARK_SCHEMA_VERSION;
  frameId: number;
  timestampMs: number;
  video: { width: number; height: number };
  hands: HandLandmarkResult[];
  pose: PoseLandmarkResult | null;
  face: FaceLandmarkResult | null;
  detection: {
    handCount: number;
    poseDetected: boolean;
    faceDetected: boolean;
  };
  latencyMs: number;
  activeModels: LandmarkModel[];
}

/** Lightweight per-frame summary used for React state (not every landmark). */
export interface LandmarkSummary {
  frameId: number;
  timestampMs: number;
  handCount: number;
  handedness: Array<string | null>;
  poseDetected: boolean;
  faceDetected: boolean;
  latencyMs: number;
}

export interface LandmarkStats {
  initMs: Partial<Record<LandmarkModel, number>>;
  averageLatencyMs: number | null;
  fps: number;
  processedFrames: number;
  handDetectionRate: number | null;
  poseDetectionRate: number | null;
  faceDetectionRate: number | null;
  device: { userAgent: string; platform: string };
}
