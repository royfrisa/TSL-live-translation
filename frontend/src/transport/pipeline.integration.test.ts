/**
 * Simulated end-to-end pipeline:
 * landmark frame (camera/MediaPipe boundary) -> contract mapping -> validation
 * -> WebSocket send -> server ack -> stream diagnostics.
 *
 * Camera capture and MediaPipe inference are represented by a synthetic
 * LandmarkFrame; FastAPI validation of the same payload shape is covered in
 * tests/backend/test_landmark_stream.py using the shared JSON fixtures.
 */

import { describe, expect, it } from "vitest";

import frameFixture from "../../../tests/fixtures/landmark_frame_v1.json";
import { mapLandmarkFrame } from "./frameMapper";
import { validateLandmarkFrameMessage } from "./messageValidation";
import { createStreamController } from "./streamController";
import type { LandmarkFrameMessage } from "./messageTypes";
import type { LandmarkFrame } from "../mediapipe/types";
import { internalLandmark, landmarkFrame } from "../test/landmarkFixtures";

const STREAM_ID = "stream-pipeline-01";

function richFrame(): LandmarkFrame {
  return landmarkFrame({
    frameId: 5,
    timestampMs: 2000,
    video: { width: 1280, height: 720 },
    hands: [
      {
        handedness: { label: "Right", score: 0.88 },
        landmarks: Array.from({ length: 21 }, (_, index) => internalLandmark({ x: index / 21 })),
        worldLandmarks: Array.from({ length: 21 }, () => ({
          x: 0.1,
          y: 0.2,
          z: 0.3,
          visibility: null,
          presence: null,
        })),
      },
    ],
    pose: { landmarks: Array.from({ length: 33 }, () => internalLandmark()), worldLandmarks: null },
    face: {
      landmarks: [internalLandmark()],
      blendshapes: [{ categoryName: "mouthSmileLeft", score: 0.4 }],
      transformationMatrix: null,
    },
    detection: { handCount: 1, poseDetected: true, faceDetected: true },
  });
}

describe("landmark streaming pipeline", () => {
  it("produces a contract message that validates and acknowledges", () => {
    const sent: string[] = [];
    const statsUpdates: number[] = [];
    let emitFrame: (frame: LandmarkFrame) => void = () => {};
    let nowMs = 100;

    const controller = createStreamController({
      subscribe: (next) => {
        emitFrame = next;
        return () => {};
      },
      client: {
        send: (payload) => {
          sent.push(payload);
          return "sent";
        },
        getState: () => "connected",
        getStreamId: () => STREAM_ID,
        getBufferedAmount: () => 0,
      },
      shareFaceData: () => true,
      now: () => nowMs,
      onStats: (stats) => statsUpdates.push(stats.framesSent),
    });
    controller.start();

    emitFrame(richFrame());

    expect(sent).toHaveLength(1);
    const message = JSON.parse(sent[0]) as LandmarkFrameMessage;
    const validation = validateLandmarkFrameMessage(message);
    expect(validation.ok).toBe(true);
    expect(message.detection).toEqual({
      hand_count: 1,
      pose_detected: true,
      face_detected: true,
    });
    expect(message.face?.blendshapes[0].category_name).toBe("mouthSmileLeft");
    expect(message.hands[0].world_landmarks?.[0].x).toBe(0.1);

    nowMs += 25;
    controller.handleServerMessage({
      schema_version: "1.0",
      type: "frame_ack",
      stream_id: STREAM_ID,
      acknowledged_sequence: 0,
      status: "accepted",
      received_at_ms: 1,
    });

    const stats = controller.getStats();
    expect(stats.framesSent).toBe(1);
    expect(stats.framesAcknowledged).toBe(1);
    expect(stats.lastAckLatencyMs).toBe(25);
    expect(statsUpdates.length).toBeGreaterThan(0);
  });

    it("matches the shared fixture shape that the backend validates", () => {
    // The JSON fixture is generated from the Pydantic schema and validated by
    // both suites, anchoring the two implementations to one contract.
    expect(validateLandmarkFrameMessage(frameFixture).ok).toBe(true);
    const mapped = mapLandmarkFrame(richFrame(), {
      streamId: STREAM_ID,
      sequence: 0,
      shareFaceData: true,
      capturedAtMs: 1,
    });
    expect(mapped).not.toBeNull();
    expect(Object.keys(mapped ?? {}).sort()).toEqual(Object.keys(frameFixture).sort());
  });
});
