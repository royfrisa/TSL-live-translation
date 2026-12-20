/**
 * Landmarker adapter: pure orchestration around injectable MediaPipe factories.
 *
 * Keeping factory creation injectable lets unit tests exercise initialization,
 * partial failure, and detection without loading the WebAssembly runtime.
 * The real factories live in mediapipeLandmarkers.ts.
 */

import type {
  FaceLandmarker,
  FaceLandmarkerResult,
  HandLandmarker,
  HandLandmarkerResult,
  PoseLandmarker,
  PoseLandmarkerResult,
} from "@mediapipe/tasks-vision";

import type { LandmarkModel, ModelStatus } from "./types";

export interface LandmarkerHandles {
  hand: HandLandmarker | null;
  pose: PoseLandmarker | null;
  face: FaceLandmarker | null;
}

export interface LandmarkerFactories {
  createHand: (options: { modelAssetPath: string }) => Promise<HandLandmarker>;
  createPose: (options: { modelAssetPath: string }) => Promise<PoseLandmarker>;
  createFace: (options: { modelAssetPath: string }) => Promise<FaceLandmarker>;
}

export interface CreateLandmarkerSetOptions {
  modelUrls: Record<LandmarkModel, string>;
  enableFace: boolean;
  factories: LandmarkerFactories;
}

export interface LandmarkerSetResult {
  handles: LandmarkerHandles;
  statuses: Record<LandmarkModel, ModelStatus>;
  /** Initialization time per successfully loaded model, in ms. */
  initMs: Partial<Record<LandmarkModel, number>>;
  /** Short technical failure reasons (debug panel only, not user copy). */
  failures: Partial<Record<LandmarkModel, string>>;
}

function errorMessage(error: unknown): string {
  if (error instanceof Error && error.message) return error.message;
  return "Unknown model initialization error";
}

/**
 * Initialize each landmarker independently: a failing face model never blocks
 * hands or pose. Models are only created when their asset URL is requested.
 */
export async function createLandmarkerSet(
  options: CreateLandmarkerSetOptions,
): Promise<LandmarkerSetResult> {
  const { modelUrls, enableFace, factories } = options;

  const handles: LandmarkerHandles = { hand: null, pose: null, face: null };
  const statuses: Record<LandmarkModel, ModelStatus> = {
    hand: "loading",
    pose: "loading",
    face: enableFace ? "loading" : "disabled",
  };
  const initMs: Partial<Record<LandmarkModel, number>> = {};
  const failures: Partial<Record<LandmarkModel, string>> = {};

  async function attempt<T>(model: LandmarkModel, create: () => Promise<T>): Promise<T | null> {
    const startedAt = performance.now();
    try {
      const handle = await create();
      statuses[model] = "ready";
      initMs[model] = Math.round(performance.now() - startedAt);
      return handle;
    } catch (error) {
      statuses[model] = "error";
      failures[model] = errorMessage(error);
      return null;
    }
  }

  const [hand, pose, face] = await Promise.all([
    attempt("hand", () => factories.createHand({ modelAssetPath: modelUrls.hand })),
    attempt("pose", () => factories.createPose({ modelAssetPath: modelUrls.pose })),
    enableFace
      ? attempt("face", () => factories.createFace({ modelAssetPath: modelUrls.face }))
      : Promise.resolve(null),
  ]);

  handles.hand = hand;
  handles.pose = pose;
  handles.face = face;

  return { handles, statuses, initMs, failures };
}

export interface DetectResults {
  hand?: HandLandmarkerResult;
  pose?: PoseLandmarkerResult;
  face?: FaceLandmarkerResult;
}

export interface DetectOutcome {
  results: DetectResults;
  /** Models whose detection threw; they should be treated as failed. */
  errors: LandmarkModel[];
}

/**
 * Run one synchronous inference pass per available model. Errors are isolated
 * per model so one broken task cannot stop the others.
 */
export function detectLandmarks(
  handles: LandmarkerHandles,
  video: HTMLVideoElement,
  timestampMs: number,
): DetectOutcome {
  const results: DetectResults = {};
  const errors: LandmarkModel[] = [];

  if (handles.hand) {
    try {
      results.hand = handles.hand.detectForVideo(video, timestampMs);
    } catch {
      errors.push("hand");
    }
  }
  if (handles.pose) {
    try {
      results.pose = handles.pose.detectForVideo(video, timestampMs);
    } catch {
      errors.push("pose");
    }
  }
  if (handles.face) {
    try {
      results.face = handles.face.detectForVideo(video, timestampMs);
    } catch {
      errors.push("face");
    }
  }

  return { results, errors };
}

/** Close every open landmarker and clear the handles. Safe to call twice. */
export function closeLandmarkerSet(handles: LandmarkerHandles): void {
  if (handles.hand) {
    try {
      handles.hand.close();
    } catch {
      // Ignore: the task may already be closed.
    }
    handles.hand = null;
  }
  if (handles.pose) {
    try {
      handles.pose.close();
    } catch {
      // Ignore.
    }
    handles.pose = null;
  }
  if (handles.face) {
    try {
      handles.face.close();
    } catch {
      // Ignore.
    }
    handles.face = null;
  }
}
