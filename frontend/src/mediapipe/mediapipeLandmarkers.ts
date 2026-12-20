/**
 * Real MediaPipe task factories and WASM fileset.
 *
 * The WASM loader and binary are bundled from the installed
 * @mediapipe/tasks-vision package via Vite `?url` imports, so the runtime is
 * version-locked to the lockfile and no unpinned CDN is used.
 */

import { FaceLandmarker, HandLandmarker, PoseLandmarker } from "@mediapipe/tasks-vision";
import type { WasmFileset } from "@mediapipe/tasks-vision";
import wasmLoaderPath from "@mediapipe/tasks-vision/wasm/vision_wasm_internal.js?url";
import wasmBinaryPath from "@mediapipe/tasks-vision/wasm/vision_wasm_internal.wasm?url";

import type { LandmarkerFactories } from "./landmarkerAdapter";
import { MAX_HANDS } from "./mediapipeConfig";

export const mediapipeWasmFileset: WasmFileset = {
  wasmLoaderPath,
  wasmBinaryPath,
};

export const mediapipeFactories: LandmarkerFactories = {
  createHand: (options) =>
    HandLandmarker.createFromOptions(mediapipeWasmFileset, {
      baseOptions: { modelAssetPath: options.modelAssetPath, delegate: "CPU" },
      runningMode: "VIDEO",
      numHands: MAX_HANDS,
      minHandDetectionConfidence: 0.5,
      minHandPresenceConfidence: 0.5,
      minTrackingConfidence: 0.5,
    }),
  createPose: (options) =>
    PoseLandmarker.createFromOptions(mediapipeWasmFileset, {
      baseOptions: { modelAssetPath: options.modelAssetPath, delegate: "CPU" },
      runningMode: "VIDEO",
      numPoses: 1,
      minPoseDetectionConfidence: 0.5,
      minPosePresenceConfidence: 0.5,
      minTrackingConfidence: 0.5,
      outputSegmentationMasks: false,
    }),
  createFace: (options) =>
    FaceLandmarker.createFromOptions(mediapipeWasmFileset, {
      baseOptions: { modelAssetPath: options.modelAssetPath, delegate: "CPU" },
      runningMode: "VIDEO",
      numFaces: 1,
      minFaceDetectionConfidence: 0.5,
      minFacePresenceConfidence: 0.5,
      minTrackingConfidence: 0.5,
      outputFaceBlendshapes: true,
      outputFacialTransformationMatrixes: true,
    }),
};
