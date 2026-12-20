/**
 * MediaPipe configuration: model asset URLs and processing defaults.
 *
 * All model files come from MediaPipe's official storage bucket, pinned to the
 * documented major version path (…/1/…). Override them with VITE_* variables
 * for local hosting; see docs/MEDIAPIPE.md for provenance and trade-offs.
 */

import type { LandmarkModel } from "./types";

/** Official, versioned model assets (Apache-2.0 MediaPipe models). */
export const DEFAULT_MODEL_URLS: Record<LandmarkModel, string> = {
  hand: "https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task",
  pose: "https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_lite/float16/1/pose_landmarker_lite.task",
  face: "https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task",
};

/** File names expected under VITE_MEDIAPIPE_MODEL_BASE_URL when self-hosting. */
export const MODEL_FILE_NAMES: Record<LandmarkModel, string> = {
  hand: "hand_landmarker.task",
  pose: "pose_landmarker_lite.task",
  face: "face_landmarker.task",
};

const MODEL_URL_ENV_KEYS: Record<LandmarkModel, string> = {
  hand: "VITE_MEDIAPIPE_HAND_MODEL_URL",
  pose: "VITE_MEDIAPIPE_POSE_MODEL_URL",
  face: "VITE_MEDIAPIPE_FACE_MODEL_URL",
};

export interface ModelUrlEnvironment {
  VITE_MEDIAPIPE_MODEL_BASE_URL?: string;
  VITE_MEDIAPIPE_HAND_MODEL_URL?: string;
  VITE_MEDIAPIPE_POSE_MODEL_URL?: string;
  VITE_MEDIAPIPE_FACE_MODEL_URL?: string;
}

function readEnv(env: ModelUrlEnvironment, key: string): string | null {
  const value = (env as Record<string, string | undefined>)[key];
  return typeof value === "string" && value.trim().length > 0 ? value.trim() : null;
}

/**
 * Resolve model URLs. Precedence per model:
 * 1. model-specific override (VITE_MEDIAPIPE_<MODEL>_MODEL_URL)
 * 2. VITE_MEDIAPIPE_MODEL_BASE_URL + standard file name
 * 3. official pinned URL
 */
export function getModelUrls(
  env?: ModelUrlEnvironment,
): Record<LandmarkModel, string> {
  const source: ModelUrlEnvironment = env ?? (import.meta.env as ModelUrlEnvironment);
  const baseUrl = readEnv(source, "VITE_MEDIAPIPE_MODEL_BASE_URL");
  const resolve = (model: LandmarkModel): string => {
    const specific = readEnv(source, MODEL_URL_ENV_KEYS[model]);
    if (specific) return specific;
    if (baseUrl) return `${baseUrl.replace(/\/+$/, "")}/${MODEL_FILE_NAMES[model]}`;
    return DEFAULT_MODEL_URLS[model];
  };

  return { hand: resolve("hand"), pose: resolve("pose"), face: resolve("face") };
}

/** Default processing cap; keeps the main thread responsive on weak devices. */
export const DEFAULT_MAX_FPS = 15;

/** Number of hands requested from the hand model. */
export const MAX_HANDS = 2;
