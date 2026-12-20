/**
 * Synthetic MediaPipe results and landmark frames for tests.
 * No real participant data; all values are made up.
 */

import type {
  FaceLandmarkerResult,
  HandLandmarkerResult,
  NormalizedLandmark as MediaPipeNormalizedLandmark,
  PoseLandmarkerResult,
} from "@mediapipe/tasks-vision";

import {
  LANDMARK_SCHEMA_VERSION,
  type LandmarkFrame,
  type NormalizedLandmark,
} from "../mediapipe/types";

export function mpLandmark(
  overrides: Partial<MediaPipeNormalizedLandmark> = {},
): MediaPipeNormalizedLandmark {
  return { x: 0.5, y: 0.5, z: 0, visibility: 0.9, ...overrides };
}

export function mpLandmarkList(
  count: number,
  overrides: Partial<MediaPipeNormalizedLandmark> = {},
): MediaPipeNormalizedLandmark[] {
  return Array.from({ length: count }, (_, index) =>
    mpLandmark({ x: index / count, y: index / count, ...overrides }),
  );
}

export function handResult(
  overrides: Partial<HandLandmarkerResult> = {},
): HandLandmarkerResult {
  return {
    landmarks: [mpLandmarkList(21)],
    worldLandmarks: [mpLandmarkList(21).map((landmark) => ({ ...landmark, visibility: 1 }))],
    handednesses: [[{ categoryName: "Left", score: 0.92, index: 0, displayName: "Left" }]],
    handedness: [[{ categoryName: "Left", score: 0.92, index: 0, displayName: "Left" }]],
    ...overrides,
  };
}

export function poseResult(
  overrides: Partial<PoseLandmarkerResult> = {},
): PoseLandmarkerResult {
  return {
    landmarks: [mpLandmarkList(33)],
    worldLandmarks: [mpLandmarkList(33).map((landmark) => ({ ...landmark, visibility: 1 }))],
    ...overrides,
  } as unknown as PoseLandmarkerResult;
}

export function faceResult(
  overrides: Partial<FaceLandmarkerResult> = {},
): FaceLandmarkerResult {
  return {
    faceLandmarks: [mpLandmarkList(478)],
    faceBlendshapes: [
      {
        categories: [
          { categoryName: "mouthSmileLeft", score: 0.4, index: 0, displayName: "" },
          { categoryName: "eyeBlinkRight", score: 0.1, index: 1, displayName: "" },
        ],
        headIndex: 0,
        headName: "",
      },
    ],
    facialTransformationMatrixes: [{ rows: 4, columns: 4, data: Array.from({ length: 16 }, () => 1) }],
    ...overrides,
  };
}

export function internalLandmark(overrides: Partial<NormalizedLandmark> = {}): NormalizedLandmark {
  return { x: 0.5, y: 0.5, z: 0, visibility: null, presence: null, ...overrides };
}

export function landmarkFrame(overrides: Partial<LandmarkFrame> = {}): LandmarkFrame {
  return {
    schemaVersion: LANDMARK_SCHEMA_VERSION,
    frameId: 1,
    timestampMs: 1000,
    video: { width: 640, height: 480 },
    hands: [
      {
        handedness: { label: "Right", score: 0.8 },
        landmarks: Array.from({ length: 21 }, (_, index) => internalLandmark({ x: index / 21 })),
        worldLandmarks: null,
      },
    ],
    pose: null,
    face: null,
    detection: { handCount: 1, poseDetected: false, faceDetected: false },
    latencyMs: 12,
    activeModels: ["hand"],
    ...overrides,
  };
}
