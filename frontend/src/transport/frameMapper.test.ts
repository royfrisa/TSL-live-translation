import { describe, expect, it } from "vitest";

import { isFrameEligible, mapLandmarkFrame } from "./frameMapper";
import { validateLandmarkFrameMessage } from "./messageValidation";
import { internalLandmark, landmarkFrame } from "../test/landmarkFixtures";

const OPTIONS = { streamId: "stream-test-01", sequence: 7, capturedAtMs: 123456, shareFaceData: false };

describe("isFrameEligible", () => {
  it("accepts frames with hands or pose", () => {
    expect(isFrameEligible(landmarkFrame(), false)).toBe(true);
    expect(
      isFrameEligible(
        landmarkFrame({ hands: [], detection: { handCount: 0, poseDetected: true, faceDetected: false } }),
        false,
      ),
    ).toBe(true);
  });

  it("ignores face-only frames without consent", () => {
    const faceOnly = landmarkFrame({
      hands: [],
      detection: { handCount: 0, poseDetected: false, faceDetected: true },
      face: { landmarks: [internalLandmark()], blendshapes: [], transformationMatrix: null },
    });

    expect(isFrameEligible(faceOnly, false)).toBe(false);
    expect(isFrameEligible(faceOnly, true)).toBe(true);
  });

  it("rejects frames without any detection", () => {
    const empty = landmarkFrame({
      hands: [],
      detection: { handCount: 0, poseDetected: false, faceDetected: false },
    });

    expect(isFrameEligible(empty, true)).toBe(false);
    expect(mapLandmarkFrame(empty, OPTIONS)).toBeNull();
  });
});

describe("mapLandmarkFrame", () => {
  it("maps a hand frame to a valid contract message", () => {
    const message = mapLandmarkFrame(landmarkFrame(), OPTIONS);

    expect(message).not.toBeNull();
    if (!message) return;
    expect(validateLandmarkFrameMessage(message).ok).toBe(true);
    expect(message.schema_version).toBe("1.0");
    expect(message.type).toBe("landmark_frame");
    expect(message.stream_id).toBe("stream-test-01");
    expect(message.sequence).toBe(7);
    expect(message.captured_at_ms).toBe(123456);
    expect(message.video).toEqual({ width: 640, height: 480 });
    expect(message.detection).toEqual({ hand_count: 1, pose_detected: false, face_detected: false });
  });

  it("preserves normalized and world coordinates separately", () => {
    const frame = landmarkFrame({
      hands: [
        {
          handedness: { label: "Left", score: 0.9 },
          landmarks: [internalLandmark({ x: 0.25, y: 0.5, z: -0.01 })],
          worldLandmarks: [
            { x: 1.5, y: -2.5, z: 0.75, visibility: 1, presence: null },
          ],
        },
      ],
    });

    const message = mapLandmarkFrame(frame, OPTIONS);

    expect(message?.hands[0].landmarks[0]).toEqual({
      x: 0.25,
      y: 0.5,
      z: -0.01,
      visibility: null,
      presence: null,
    });
    expect(message?.hands[0].world_landmarks?.[0]).toEqual({
      x: 1.5,
      y: -2.5,
      z: 0.75,
      visibility: 1,
      presence: null,
    });
    expect(message?.hands[0].handedness).toEqual({ label: "Left", score: 0.9 });
  });

  it("keeps null handedness when the model does not provide it", () => {
    const frame = landmarkFrame({
      hands: [
        {
          handedness: { label: null, score: null },
          landmarks: [internalLandmark()],
          worldLandmarks: null,
        },
      ],
    });

    const message = mapLandmarkFrame(frame, OPTIONS);

    expect(message?.hands[0].handedness).toEqual({ label: null, score: null });
    expect(message?.hands[0].world_landmarks).toBeNull();
  });

  it("maps pose landmarks and metadata", () => {
    const frame = landmarkFrame({
      hands: [],
      pose: { landmarks: [internalLandmark({ visibility: 0.8 })], worldLandmarks: null },
      detection: { handCount: 0, poseDetected: true, faceDetected: false },
    });

    const message = mapLandmarkFrame(frame, OPTIONS);

    expect(message?.pose?.landmarks[0].visibility).toBe(0.8);
    expect(message?.pose?.world_landmarks).toBeNull();
    expect(message?.detection.pose_detected).toBe(true);
  });

  it("omits face data unless the user opted in", () => {
    const frame = landmarkFrame({
      face: {
        landmarks: [internalLandmark()],
        blendshapes: [{ categoryName: "mouthSmileLeft", score: 0.4 }],
        transformationMatrix: [1],
      },
      detection: { handCount: 1, poseDetected: false, faceDetected: true },
    });

    const message = mapLandmarkFrame(frame, { ...OPTIONS, shareFaceData: false });

    expect(message?.face).toBeNull();
    // Detection metadata describes the transmitted payload.
    expect(message?.detection.face_detected).toBe(false);
    expect(validateLandmarkFrameMessage(message).ok).toBe(true);
  });

  it("includes blendshapes but not the face mesh when sharing is enabled", () => {
    const frame = landmarkFrame({
      face: {
        landmarks: [internalLandmark()],
        blendshapes: [{ categoryName: "mouthSmileLeft", score: 0.4 }],
        transformationMatrix: [1],
      },
      detection: { handCount: 1, poseDetected: false, faceDetected: true },
    });

    const message = mapLandmarkFrame(frame, { ...OPTIONS, shareFaceData: true });

    expect(message?.detection.face_detected).toBe(true);
    expect(message?.face).toEqual({
      landmarks: null,
      blendshapes: [{ category_name: "mouthSmileLeft", score: 0.4 }],
    });
    expect(validateLandmarkFrameMessage(message).ok).toBe(true);
  });

  it("includes the face mesh only when explicitly requested", () => {
    const frame = landmarkFrame({
      face: {
        landmarks: [internalLandmark({ x: 0.3 })],
        blendshapes: [],
        transformationMatrix: null,
      },
      detection: { handCount: 1, poseDetected: false, faceDetected: true },
    });

    const message = mapLandmarkFrame(frame, {
      ...OPTIONS,
      shareFaceData: true,
      includeFaceLandmarks: true,
    });

    expect(message?.face?.landmarks?.[0].x).toBe(0.3);
    expect(validateLandmarkFrameMessage(message).ok).toBe(true);
  });

  it("derives a capture timestamp from the frame clock when not injected", () => {
    const message = mapLandmarkFrame(landmarkFrame({ timestampMs: 500 }), {
      streamId: "stream-test-01",
      sequence: 0,
      shareFaceData: false,
    });

    expect(message?.captured_at_ms).toBe(Math.round(performance.timeOrigin + 500));
  });
});
