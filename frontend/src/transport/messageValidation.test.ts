import { describe, expect, it } from "vitest";

import ackFixture from "../../../tests/fixtures/frame_ack_v1.json";
import frameFixture from "../../../tests/fixtures/landmark_frame_v1.json";
import errorFixture from "../../../tests/fixtures/stream_error_v1.json";
import {
  isValidLandmarkPoint,
  parseServerMessage,
  validateFrameAck,
  validateLandmarkFrameMessage,
  validateServerMessage,
  validateStreamError,
} from "./messageValidation";

function clone<T>(value: T): T {
  return JSON.parse(JSON.stringify(value)) as T;
}

function mutate(change: (frame: Record<string, unknown>) => void): Record<string, unknown> {
  const frame = clone(frameFixture) as unknown as Record<string, unknown>;
  change(frame);
  return frame;
}

describe("shared contract fixtures", () => {
  it("accepts the fixture also validated by Pydantic", () => {
    const result = validateLandmarkFrameMessage(frameFixture);

    expect(result.ok).toBe(true);
    if (result.ok) {
      expect(result.value.type).toBe("landmark_frame");
      expect(result.value.schema_version).toBe("1.0");
      expect(result.value.stream_id).toBe("stream-demo-0001");
    }
  });

  it("accepts the ack and error fixtures", () => {
    expect(validateFrameAck(ackFixture).ok).toBe(true);
    expect(validateStreamError(errorFixture).ok).toBe(true);
    expect(validateServerMessage(ackFixture).ok).toBe(true);
    expect(validateServerMessage(errorFixture).ok).toBe(true);
  });
});

describe("validateLandmarkFrameMessage", () => {
  it.each([
    ["not an object", 42],
    ["null", null],
    ["array", []],
  ])("rejects %s", (_label, value) => {
    expect(validateLandmarkFrameMessage(value).ok).toBe(false);
  });

  it.each([
    ["wrong schema version", mutate((f) => (f.schema_version = "2.0"))],
    ["wrong message type", mutate((f) => (f.type = "prediction"))],
    ["short stream id", mutate((f) => (f.stream_id = "short"))],
    ["invalid stream id characters", mutate((f) => (f.stream_id = "stream id with spaces"))],
    ["negative sequence", mutate((f) => (f.sequence = -1))],
    ["fractional sequence", mutate((f) => (f.sequence = 1.5))],
    ["negative timestamp", mutate((f) => (f.captured_at_ms = -1))],
    ["zero video width", mutate((f) => ((f.video as Record<string, unknown>).width = 0))],
    [
      "excessive video width",
      mutate((f) => ((f.video as Record<string, unknown>).width = 99999)),
    ],
    [
      "unexpected top-level field",
      mutate((f) => (f.extra = true)),
    ],
    [
      "hand count mismatch",
      mutate((f) => ((f.detection as Record<string, unknown>).hand_count = 0)),
    ],
    [
      "pose flag mismatch",
      mutate((f) => ((f.detection as Record<string, unknown>).pose_detected = false)),
    ],
    [
      "face flag mismatch",
      mutate((f) => ((f.detection as Record<string, unknown>).face_detected = true)),
    ],
    [
      "short hand landmark list",
      mutate((f) => {
        const hand = (f.hands as Array<Record<string, unknown>>)[0];
        hand.landmarks = (hand.landmarks as unknown[]).slice(0, 20);
      }),
    ],
    [
      "unexpected coordinate key",
      mutate((f) => {
        const hand = (f.hands as Array<Record<string, unknown>>)[0];
        (hand.landmarks as Array<Record<string, unknown>>)[0].w = 1;
      }),
    ],
    [
      "non-finite coordinate",
      mutate((f) => {
        const hand = (f.hands as Array<Record<string, unknown>>)[0];
        (hand.landmarks as Array<Record<string, unknown>>)[0].x = Number.NaN;
      }),
    ],
    [
      "out-of-range visibility",
      mutate((f) => {
        const hand = (f.hands as Array<Record<string, unknown>>)[0];
        (hand.landmarks as Array<Record<string, unknown>>)[0].visibility = 1.5;
      }),
    ],
    [
      "out-of-range handedness score",
      mutate((f) => {
        const hand = (f.hands as Array<Record<string, unknown>>)[0];
        (hand.handedness as Record<string, unknown>).score = 2;
      }),
    ],
    [
      "short pose landmark list",
      mutate((f) => ((f.pose as Record<string, unknown>).landmarks = [])),
    ],
    [
      "invalid blendshape score",
      mutate((f) => {
        f.detection = { hand_count: 1, pose_detected: true, face_detected: true };
        f.face = { landmarks: null, blendshapes: [{ category_name: "x", score: 3 }] };
      }),
    ],
    [
      "empty face landmark list",
      mutate((f) => {
        f.detection = { hand_count: 1, pose_detected: true, face_detected: true };
        f.face = { landmarks: [], blendshapes: [] };
      }),
    ],
    [
      "too many hands",
      mutate((f) => {
        const hand = (f.hands as unknown[])[0];
        f.hands = [hand, hand, hand];
        (f.detection as Record<string, unknown>).hand_count = 3;
      }),
    ],
  ])("rejects %s", (_label, frame) => {
    expect(validateLandmarkFrameMessage(frame).ok).toBe(false);
  });

  it("accepts explicit null face and optional world coordinates", () => {
    const frame = mutate((f) => {
      f.face = null;
      (f.hands as Array<Record<string, unknown>>)[0].world_landmarks = null;
      (f.pose as Record<string, unknown>).world_landmarks = null;
    });

    expect(validateLandmarkFrameMessage(frame).ok).toBe(true);
  });
});

describe("isValidLandmarkPoint", () => {
  it("accepts required coordinates and optional confidence", () => {
    expect(isValidLandmarkPoint({ x: 0, y: 1, z: -2 })).toBe(true);
    expect(isValidLandmarkPoint({ x: 0, y: 1, z: -2, visibility: 0.5, presence: null })).toBe(true);
  });

  it("rejects missing coordinates or extra dimensions", () => {
    expect(isValidLandmarkPoint({ x: 0, y: 1 })).toBe(false);
    expect(isValidLandmarkPoint({ x: 0, y: 1, z: 2, w: 3 })).toBe(false);
    expect(isValidLandmarkPoint({ x: "0", y: 1, z: 2 })).toBe(false);
  });
});

describe("server messages", () => {
  it("rejects malformed acks", () => {
    expect(validateFrameAck({ ...ackFixture, status: "maybe" }).ok).toBe(false);
    expect(validateFrameAck({ ...ackFixture, acknowledged_sequence: -1 }).ok).toBe(false);
    expect(validateFrameAck({ ...ackFixture, extra: 1 }).ok).toBe(false);
    expect(validateFrameAck({ ...ackFixture, type: "error" }).ok).toBe(false);
  });

  it("rejects malformed errors", () => {
    expect(validateStreamError({ ...errorFixture, code: "made_up" }).ok).toBe(false);
    expect(validateStreamError({ ...errorFixture, message: "" }).ok).toBe(false);
    expect(
      validateStreamError({ ...errorFixture, details: [{ loc: [], msg: "x" }] }).ok,
    ).toBe(false);
  });

  it("rejects unknown message types", () => {
    expect(validateServerMessage({ type: "prediction" }).ok).toBe(false);
  });

  it("parseServerMessage returns null for invalid JSON or invalid payloads", () => {
    expect(parseServerMessage("{broken")).toBeNull();
    expect(parseServerMessage(JSON.stringify({ type: "frame_ack" }))).toBeNull();
    expect(parseServerMessage(JSON.stringify({ ...ackFixture, status: "bogus" }))).toBeNull();
  });

  it("parseServerMessage returns validated messages", () => {
    expect(parseServerMessage(JSON.stringify(ackFixture))).toMatchObject({
      type: "frame_ack",
      status: "accepted",
    });
    expect(parseServerMessage(JSON.stringify(errorFixture))).toMatchObject({
      type: "error",
      code: "invalid_message",
    });
  });
});
