import { describe, expect, it, vi } from "vitest";
import type { Mock } from "vitest";

import { createStreamController } from "./streamController";
import type { StreamControllerClient } from "./streamController";
import { validateLandmarkFrameMessage } from "./messageValidation";
import type { LandmarkFrameMessage, ServerMessage } from "./messageTypes";
import type { ConnectionState } from "./streamTypes";
import type { SendResult } from "./websocketClient";
import type { LandmarkFrame } from "../mediapipe/types";
import { internalLandmark, landmarkFrame } from "../test/landmarkFixtures";

const STREAM_ID = "stream-controller-01";

interface FakeClient extends StreamControllerClient {
  send: Mock<(payload: string) => SendResult>;
  getState: Mock<() => ConnectionState>;
  getStreamId: Mock<() => string | null>;
  getBufferedAmount: Mock<() => number>;
}

function fakeClient(overrides: Partial<FakeClient> = {}): FakeClient {
  return {
    send: vi.fn((): SendResult => "sent"),
    getState: vi.fn((): ConnectionState => "connected"),
    getStreamId: vi.fn(() => STREAM_ID),
    getBufferedAmount: vi.fn(() => 0),
    ...overrides,
  };
}

function setup(options: {
  client?: FakeClient;
  shareFaceData?: () => boolean;
  maxSendFps?: number;
} = {}) {
  let listener: ((frame: LandmarkFrame) => void) | null = null;
  const unsubscribe = vi.fn();
  const subscribe = vi.fn((next: (frame: LandmarkFrame) => void) => {
    listener = next;
    return unsubscribe;
  });
  const onStats = vi.fn();
  let nowMs = 0;
  const client = options.client ?? fakeClient();

  const controller = createStreamController({
    subscribe,
    client,
    shareFaceData: options.shareFaceData,
    maxSendFps: options.maxSendFps,
    now: () => nowMs,
    onStats,
  });

  return {
    controller,
    client,
    subscribe,
    unsubscribe,
    onStats,
    emit: (frame: LandmarkFrame) => listener?.(frame),
    advance: (ms: number) => {
      nowMs += ms;
    },
  };
}

function sentMessages(client: FakeClient): LandmarkFrameMessage[] {
  return client.send.mock.calls.map(
    ([payload]) => JSON.parse(String(payload)) as LandmarkFrameMessage,
  );
}

function ack(sequence: number, status: "accepted" | "duplicate" | "out_of_order" = "accepted"): ServerMessage {
  return {
    schema_version: "1.0",
    type: "frame_ack",
    stream_id: STREAM_ID,
    acknowledged_sequence: sequence,
    status,
    received_at_ms: 1,
  };
}

describe("stream lifecycle", () => {
  it("subscribes on start and unsubscribes on stop", () => {
    const harness = setup();

    harness.controller.start();
    expect(harness.subscribe).toHaveBeenCalledTimes(1);

    harness.controller.stop();
    expect(harness.unsubscribe).toHaveBeenCalledTimes(1);
  });

  it("does not subscribe twice", () => {
    const harness = setup();

    harness.controller.start();
    harness.controller.start();

    expect(harness.subscribe).toHaveBeenCalledTimes(1);
  });

  it("ignores frames after stop", () => {
    const harness = setup();
    harness.controller.start();
    const emit = harness.emit;
    harness.controller.stop();
    harness.advance(1000);

    emit(landmarkFrame());

    expect(harness.client.send).not.toHaveBeenCalled();
  });
});

describe("sending", () => {
  it("sends an eligible frame as a valid contract message", () => {
    const harness = setup();
    harness.controller.start();

    harness.emit(landmarkFrame());

    expect(harness.client.send).toHaveBeenCalledTimes(1);
    const [message] = sentMessages(harness.client);
    expect(validateLandmarkFrameMessage(message).ok).toBe(true);
    expect(message.sequence).toBe(0);
    expect(message.stream_id).toBe(STREAM_ID);
    const stats = harness.controller.getStats();
    expect(stats.framesSent).toBe(1);
    expect(stats.lastPayloadBytes).toBeGreaterThan(0);
    expect(stats.maxPayloadBytes).toBe(stats.lastPayloadBytes);
  });

  it("increments sequence numbers for sent frames", () => {
    const harness = setup();
    harness.controller.start();

    harness.emit(landmarkFrame());
    harness.advance(100);
    harness.emit(landmarkFrame());
    harness.advance(100);
    harness.emit(landmarkFrame());

    expect(sentMessages(harness.client).map((message) => message.sequence)).toEqual([0, 1, 2]);
  });

  it("throttles to the configured transmission rate", () => {
    const harness = setup({ maxSendFps: 10 });
    harness.controller.start();

    harness.emit(landmarkFrame());
    harness.advance(50);
    harness.emit(landmarkFrame());
    harness.advance(50);
    harness.emit(landmarkFrame());

    expect(harness.client.send).toHaveBeenCalledTimes(2);
    const stats = harness.controller.getStats();
    expect(stats.framesReceived).toBe(3);
    expect(stats.framesDropped).toBe(1);
  });

  it("does not send frames without detections", () => {
    const harness = setup();
    harness.controller.start();
    const empty = landmarkFrame({
      hands: [],
      detection: { handCount: 0, poseDetected: false, faceDetected: false },
    });

    harness.emit(empty);

    expect(harness.client.send).not.toHaveBeenCalled();
    const stats = harness.controller.getStats();
    expect(stats.framesReceived).toBe(1);
    expect(stats.framesEligible).toBe(0);
    expect(stats.framesDropped).toBe(0);
  });

  it("drops frames while disconnected", () => {
    const client = fakeClient({ getState: vi.fn((): ConnectionState => "disconnected") });
    const harness = setup({ client });
    harness.controller.start();

    harness.emit(landmarkFrame());

    expect(client.send).not.toHaveBeenCalled();
    expect(harness.controller.getStats().framesDropped).toBe(1);
  });

  it("drops frames under socket backpressure", () => {
    const client = fakeClient({ getBufferedAmount: vi.fn(() => 1024 * 1024) });
    const harness = setup({ client });
    harness.controller.start();

    harness.emit(landmarkFrame());

    expect(client.send).not.toHaveBeenCalled();
    expect(harness.controller.getStats().framesDropped).toBe(1);
  });

  it("counts frames the socket refuses", () => {
    const client = fakeClient({ send: vi.fn((): SendResult => "dropped") });
    const harness = setup({ client });
    harness.controller.start();

    harness.emit(landmarkFrame());

    expect(harness.controller.getStats().framesDropped).toBe(1);
    expect(harness.controller.getStats().framesSent).toBe(0);
  });

  it("counts contract-invalid frames without sending them", () => {
    const harness = setup();
    harness.controller.start();
    const invalid = landmarkFrame();
    invalid.hands[0].landmarks[0] = internalLandmark({ x: Number.NaN });

    harness.emit(invalid);

    expect(harness.client.send).not.toHaveBeenCalled();
    expect(harness.controller.getStats().framesInvalid).toBe(1);
  });

  it("resets the sequence when the stream id changes", () => {
    let streamId = STREAM_ID;
    const client = fakeClient({ getStreamId: vi.fn(() => streamId) });
    const harness = setup({ client });
    harness.controller.start();

    harness.emit(landmarkFrame());
    harness.advance(100);
    streamId = "stream-controller-02";
    harness.emit(landmarkFrame());

    expect(sentMessages(client).map((message) => [message.stream_id, message.sequence])).toEqual([
      [STREAM_ID, 0],
      ["stream-controller-02", 0],
    ]);
  });
});

describe("face consent", () => {
  function faceFrame(): LandmarkFrame {
    return landmarkFrame({
      face: {
        landmarks: [internalLandmark()],
        blendshapes: [{ categoryName: "mouthSmileLeft", score: 0.4 }],
        transformationMatrix: null,
      },
      detection: { handCount: 1, poseDetected: false, faceDetected: true },
    });
  }

  it("excludes face data by default", () => {
    const harness = setup();
    harness.controller.start();

    harness.emit(faceFrame());

    const [message] = sentMessages(harness.client);
    expect(message.face).toBeNull();
    expect(message.detection.face_detected).toBe(false);
  });

  it("includes face data only when consent is enabled", () => {
    let consent = false;
    const harness = setup({ shareFaceData: () => consent });
    harness.controller.start();

    harness.emit(faceFrame());
    consent = true;
    harness.advance(100);
    harness.emit(faceFrame());

    const messages = sentMessages(harness.client);
    expect(messages[0].face).toBeNull();
    expect(messages[1].face?.blendshapes).toEqual([
      { category_name: "mouthSmileLeft", score: 0.4 },
    ]);
    expect(messages[1].detection.face_detected).toBe(true);
  });
});

describe("acknowledgements", () => {
  it("tracks acknowledged frames and latency", () => {
    const harness = setup();
    harness.controller.start();
    harness.advance(10);
    harness.emit(landmarkFrame());

    harness.advance(40);
    harness.controller.handleServerMessage(ack(0));

    const stats = harness.controller.getStats();
    expect(stats.framesAcknowledged).toBe(1);
    expect(stats.lastAckLatencyMs).toBe(40);
    expect(stats.averageAckLatencyMs).toBe(40);
  });

  it("counts acks without a matching sent frame", () => {
    const harness = setup();

    harness.controller.handleServerMessage(ack(99));

    const stats = harness.controller.getStats();
    expect(stats.framesAcknowledged).toBe(1);
    expect(stats.lastAckLatencyMs).toBeNull();
  });

  it("records caption events separately from predictions", () => {
    const harness = setup();

    harness.controller.handleServerMessage({
      schema_version: "1.0",
      type: "caption_update",
      stream_id: STREAM_ID,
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
    });

    const stats = harness.controller.getStats();
    expect(stats.captionsReceived).toBe(1);
    expect(stats.lastCaptionStatus).toBe("caption_ready");
    expect(stats.lastCaptionGloss).toBe("SYNTH_GREETING");
    expect(stats.predictionsReceived).toBe(0);
  });

  it("records prediction events separately from acks", () => {
    const harness = setup();

    harness.controller.handleServerMessage({
      schema_version: "1.0",
      type: "sign_prediction",
      stream_id: STREAM_ID,
      window_id: 0,
      sequence_start: 0,
      sequence_end: 15,
      status: "recognized",
      gloss_id: "MOCK_GREETING",
      confidence: 0.5,
      model_version: "mock-0",
      latency_ms: 10,
      is_mock: true,
    });

    const stats = harness.controller.getStats();
    expect(stats.predictionsReceived).toBe(1);
    expect(stats.lastPredictionStatus).toBe("recognized");
    expect(stats.lastPredictionGloss).toBe("MOCK_GREETING");
    expect(stats.framesAcknowledged).toBe(0);
  });

  it("routes server errors to the error callback", () => {
    const onServerError = vi.fn();
    let listener: ((frame: LandmarkFrame) => void) | null = null;
    const controller = createStreamController({
      subscribe: (next) => {
        listener = next;
        return () => {};
      },
      client: fakeClient(),
      onServerError,
    });
    void listener;
    controller.handleServerMessage({
      schema_version: "1.0",
      type: "error",
      stream_id: STREAM_ID,
      code: "invalid_message",
      message: "Landmark frame failed validation.",
      details: [],
    });

    expect(onServerError).toHaveBeenCalledWith(
      expect.objectContaining({ code: "invalid_message" }),
    );
  });
});
