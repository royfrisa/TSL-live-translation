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

describe("sign prediction messages", () => {
  const prediction = {
    schema_version: "1.0",
    type: "sign_prediction",
    stream_id: "stream-demo-0001",
    window_id: 0,
    sequence_start: 0,
    sequence_end: 15,
    status: "recognized",
    gloss_id: "MOCK_GREETING",
    confidence: 0.5,
    model_version: "mock-0",
    latency_ms: 12.5,
    is_mock: true,
  };

  it("accepts a recognized prediction", () => {
    expect(parseServerMessage(JSON.stringify(prediction))).toMatchObject({
      type: "sign_prediction",
      status: "recognized",
      is_mock: true,
    });
  });

  it("accepts a no-sign event without a gloss", () => {
    expect(
      parseServerMessage(
        JSON.stringify({
          ...prediction,
          status: "no_sign_detected",
          gloss_id: null,
          confidence: null,
        }),
      ),
    ).toMatchObject({ status: "no_sign_detected", gloss_id: null });
  });

  it.each([
    ["recognized without gloss", { gloss_id: null }],
    ["no-sign with gloss", { status: "no_sign_detected" }],
    ["unknown status", { status: "maybe" }],
    ["negative window", { window_id: -1 }],
    ["reversed sequence", { sequence_start: 5, sequence_end: 4 }],
    ["confidence out of range", { confidence: 2 }],
    ["non-boolean mock flag", { is_mock: "yes" }],
    ["translation field", { thai_caption: "สวัสดี" }],
  ])("rejects %s", (_label, overrides) => {
    expect(parseServerMessage(JSON.stringify({ ...prediction, ...overrides }))).toBeNull();
  });
});

describe("caption update messages", () => {
  const caption = {
    schema_version: "1.0",
    type: "caption_update",
    stream_id: "stream-demo-0001",
    window_id: 0,
    gloss_id: "SYNTH_GREETING",
    thai_caption: "[ทดสอบ] ทักทาย",
    english_caption: "[TEST] greeting",
    caption_status: "caption_ready",
    vocabulary_version: "0.0.1-test",
    model_version: "mock-0",
    confidence: 0.5,
    prediction_timestamp_ms: 1000,
    is_mock: false,
    usage_note: null,
  };

  it("accepts an approved bilingual caption", () => {
    expect(parseServerMessage(JSON.stringify(caption))).toMatchObject({
      type: "caption_update",
      caption_status: "caption_ready",
      thai_caption: "[ทดสอบ] ทักทาย",
    });
  });

  it("accepts a non-ready status without text", () => {
    expect(
      parseServerMessage(
        JSON.stringify({
          ...caption,
          caption_status: "unknown_gloss",
          thai_caption: null,
          english_caption: null,
        }),
      ),
    ).toMatchObject({ caption_status: "unknown_gloss", thai_caption: null });
  });

  it("accepts a partial translation with sequence metadata", () => {
    expect(
      parseServerMessage(
        JSON.stringify({
          ...caption,
          gloss_id: null,
          gloss_sequence: ["G01", "G02"],
          thai_caption: "[ทดสอบ] บางส่วน",
          english_caption: null,
          caption_status: "partial_translation",
          sequence_start: 0,
          sequence_end: 9,
        }),
      ),
    ).toMatchObject({
      type: "caption_update",
      caption_status: "partial_translation",
      gloss_id: null,
      gloss_sequence: ["G01", "G02"],
      english_caption: null,
    });
  });

  it.each([
    ["ready without Thai", { thai_caption: null }],
    ["ready without English", { english_caption: null }],
    ["ready without gloss", { gloss_id: null }],
    ["unknown with text", { caption_status: "unknown_gloss" }],
    [
      "partial without gloss",
      {
        caption_status: "partial_translation",
        gloss_id: null,
        gloss_sequence: null,
        thai_caption: "[ทดสอบ]",
        english_caption: null,
      },
    ],
    [
      "partial without text",
      {
        caption_status: "partial_translation",
        gloss_id: null,
        gloss_sequence: ["G01"],
        thai_caption: null,
        english_caption: null,
      },
    ],
    [
      "partial with empty text",
      {
        caption_status: "partial_translation",
        gloss_id: null,
        gloss_sequence: ["G01"],
        thai_caption: "",
        english_caption: null,
      },
    ],
    ["unknown status", { caption_status: "maybe" }],
    ["empty vocabulary version", { vocabulary_version: "" }],
    ["confidence out of range", { confidence: 2 }],
    ["negative window", { window_id: -1 }],
    ["non-boolean mock flag", { is_mock: "no" }],
    ["non-string usage note", { usage_note: 3 }],
    ["unexpected translation field", { translation: "x" }],
    ["empty gloss sequence", { gloss_sequence: [] }],
    ["malformed gloss sequence token", { gloss_sequence: ["G01", 7] }],
    ["whitespace gloss sequence token", { gloss_sequence: [" G01"] }],
    ["negative sequence start", { sequence_start: -1 }],
    ["reversed sequence", { sequence_start: 5, sequence_end: 4 }],
    ["empty string caption", { thai_caption: "" }],
  ])("rejects %s", (_label, overrides) => {
    expect(parseServerMessage(JSON.stringify({ ...caption, ...overrides }))).toBeNull();
  });
});
