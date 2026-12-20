import { describe, expect, it } from "vitest";

import {
  buildLandmarkFrame,
  convertFaceResult,
  convertHandResult,
  convertPoseResult,
  isLandmarkFrame,
  toNormalizedLandmark,
  toWorldLandmark,
} from "./convertResults";
import { LANDMARK_SCHEMA_VERSION } from "./types";
import {
  faceResult,
  handResult,
  landmarkFrame,
  mpLandmark,
  poseResult,
} from "../test/landmarkFixtures";

describe("toNormalizedLandmark / toWorldLandmark", () => {
  it("preserves coordinates and confidence values", () => {
    expect(
      toNormalizedLandmark(mpLandmark({ x: 0.1, y: 0.2, z: -0.3, visibility: 0.7, presence: 0.6 })),
    ).toEqual({ x: 0.1, y: 0.2, z: -0.3, visibility: 0.7, presence: 0.6 });
  });

  it("uses null for confidence values the model does not provide", () => {
    expect(toNormalizedLandmark({ x: 0, y: 0, z: 0 } as never)).toEqual({
      x: 0,
      y: 0,
      z: 0,
      visibility: null,
      presence: null,
    });
  });

  it("rejects non-finite coordinates", () => {
    expect(toNormalizedLandmark(mpLandmark({ x: Number.NaN }))).toBeNull();
    expect(toWorldLandmark(mpLandmark({ y: Number.POSITIVE_INFINITY }))).toBeNull();
  });
});

describe("convertHandResult", () => {
  it("preserves handedness, normalized and world landmarks separately", () => {
    const [hand] = convertHandResult(handResult());

    expect(hand.landmarks).toHaveLength(21);
    expect(hand.worldLandmarks).toHaveLength(21);
    expect(hand.handedness).toEqual({ label: "Left", score: 0.92 });
    // World landmarks are metric values, not the normalized ones.
    expect(hand.worldLandmarks?.[0]).not.toEqual(hand.landmarks[0]);
  });

  it("does not swap left and right hands", () => {
    const [hand] = convertHandResult(
      handResult({
        handedness: [[{ categoryName: "Right", score: 0.5, index: 0, displayName: "Right" }]],
      }),
    );

    expect(hand.handedness.label).toBe("Right");
  });

  it("uses null handedness when the model provides none", () => {
    const [hand] = convertHandResult(handResult({ handedness: [], handednesses: [] }));

    expect(hand.handedness).toEqual({ label: null, score: null });
  });

  it("falls back to the deprecated handednesses field", () => {
    const [hand] = convertHandResult(
      handResult({
        handedness: undefined as never,
        handednesses: [[{ categoryName: "Left", score: 0.3, index: 0, displayName: "" }]],
      }),
    );

    expect(hand.handedness).toEqual({ label: "Left", score: 0.3 });
  });

  it("returns an empty list when no hands are detected", () => {
    expect(convertHandResult(handResult({ landmarks: [], worldLandmarks: [] }))).toEqual([]);
  });

  it("supports two hands", () => {
    const hands = convertHandResult(
      handResult({
        landmarks: [[...Array(21)].map(() => mpLandmark()), [...Array(21)].map(() => mpLandmark())],
        worldLandmarks: [],
        handedness: [
          [{ categoryName: "Left", score: 0.9, index: 0, displayName: "" }],
          [{ categoryName: "Right", score: 0.8, index: 0, displayName: "" }],
        ],
      }),
    );

    expect(hands.map((hand) => hand.handedness.label)).toEqual(["Left", "Right"]);
    expect(hands[0].worldLandmarks).toBeNull();
  });

  it("drops a hand with incomplete landmark data instead of shifting indices", () => {
    const incomplete = [...Array(21)].map(() => mpLandmark());
    incomplete[7] = mpLandmark({ z: Number.NaN });

    const hands = convertHandResult(handResult({ landmarks: [incomplete] }));

    expect(hands).toEqual([]);
  });
});

describe("convertPoseResult", () => {
  it("preserves pose landmarks and visibility", () => {
    const pose = convertPoseResult(poseResult());

    expect(pose?.landmarks).toHaveLength(33);
    expect(pose?.landmarks[0].visibility).toBe(0.9);
    expect(pose?.worldLandmarks).toHaveLength(33);
  });

  it("returns null when no pose is detected", () => {
    expect(convertPoseResult(poseResult({ landmarks: [] }))).toBeNull();
    expect(convertPoseResult(null)).toBeNull();
    expect(convertPoseResult(undefined)).toBeNull();
  });

  it("returns null for malformed pose landmarks", () => {
    const malformed = [...Array(33)].map(() => mpLandmark());
    malformed[0] = mpLandmark({ x: Number.NaN });

    expect(convertPoseResult(poseResult({ landmarks: [malformed] }))).toBeNull();
  });
});

describe("convertFaceResult", () => {
  it("preserves face landmarks, all blendshape categories, and the matrix", () => {
    const face = convertFaceResult(faceResult());

    expect(face?.landmarks).toHaveLength(478);
    expect(face?.blendshapes).toEqual([
      { categoryName: "mouthSmileLeft", score: 0.4 },
      { categoryName: "eyeBlinkRight", score: 0.1 },
    ]);
    expect(face?.transformationMatrix).toHaveLength(16);
  });

  it("returns empty blendshapes when they were not requested", () => {
    const face = convertFaceResult(faceResult({ faceBlendshapes: [] }));

    expect(face?.blendshapes).toEqual([]);
  });

  it("uses null for a missing or invalid transformation matrix", () => {
    expect(convertFaceResult(faceResult({ facialTransformationMatrixes: [] }))?.transformationMatrix).toBeNull();
    expect(
      convertFaceResult(
        faceResult({
          facialTransformationMatrixes: [{ rows: 4, columns: 4, data: [Number.NaN] }],
        }),
      )?.transformationMatrix,
    ).toBeNull();
  });

  it("uses only the first face for the configured single-face setup", () => {
    const face = convertFaceResult(
      faceResult({
        faceLandmarks: [
          [...Array(478)].map(() => mpLandmark({ x: 0.1 })),
          [...Array(478)].map(() => mpLandmark({ x: 0.9 })),
        ],
      }),
    );

    expect(face?.landmarks[0].x).toBe(0.1);
  });

  it("returns null when no face is detected", () => {
    expect(convertFaceResult(faceResult({ faceLandmarks: [] }))).toBeNull();
    expect(convertFaceResult(undefined)).toBeNull();
  });
});

describe("buildLandmarkFrame", () => {
  it("builds a versioned frame with detection summary and active models", () => {
    const frame = buildLandmarkFrame({
      frameId: 4,
      timestampMs: 1234,
      videoWidth: 1280,
      videoHeight: 720,
      handResult: handResult(),
      poseResult: poseResult(),
      faceResult: null,
      latencyMs: 21.5,
      activeModels: ["hand", "pose"],
    });

    expect(frame.schemaVersion).toBe(LANDMARK_SCHEMA_VERSION);
    expect(frame.video).toEqual({ width: 1280, height: 720 });
    expect(frame.detection).toEqual({ handCount: 1, poseDetected: true, faceDetected: false });
    expect(frame.activeModels).toEqual(["hand", "pose"]);
    expect(frame.latencyMs).toBe(21.5);
    expect(isLandmarkFrame(frame)).toBe(true);
  });

  it("represents missing detections explicitly", () => {
    const frame = buildLandmarkFrame({
      frameId: 0,
      timestampMs: 1,
      videoWidth: 640,
      videoHeight: 480,
      latencyMs: 5,
      activeModels: ["hand"],
    });

    expect(frame.hands).toEqual([]);
    expect(frame.pose).toBeNull();
    expect(frame.face).toBeNull();
    expect(frame.detection).toEqual({ handCount: 0, poseDetected: false, faceDetected: false });
  });
});

describe("isLandmarkFrame", () => {
  it("accepts a valid frame", () => {
    expect(isLandmarkFrame(landmarkFrame())).toBe(true);
  });

  it.each([
    ["null", null],
    ["wrong schema version", { ...landmarkFrame(), schemaVersion: "tsl-landmarks-0" }],
    ["mismatched hand count", { ...landmarkFrame(), detection: { handCount: 2, poseDetected: false, faceDetected: false } }],
    ["non-finite landmark", { ...landmarkFrame(), hands: [{ ...landmarkFrame().hands[0], landmarks: [{ x: Number.NaN, y: 0, z: 0, visibility: null, presence: null }] }] }],
    ["missing video dimensions", { ...landmarkFrame(), video: { width: Number.NaN, height: 480 } }],
  ])("rejects %s", (_label, value) => {
    expect(isLandmarkFrame(value)).toBe(false);
  });
});
