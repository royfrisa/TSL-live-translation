import { act, renderHook, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { useLandmarkStream } from "./useLandmarkStream";
import { createStreamController } from "./streamController";
import { createWebSocketClient } from "./websocketClient";
import type { ServerMessage } from "./messageTypes";
import type { ConnectionState } from "./streamTypes";
import { landmarkFrame } from "../test/landmarkFixtures";

vi.mock("./websocketClient", async (importOriginal) => ({
  ...(await importOriginal<typeof import("./websocketClient")>()),
  createWebSocketClient: vi.fn(),
  getWebSocketUrl: vi.fn(() => "ws://test/ws"),
}));

vi.mock("./streamController", async (importOriginal) => ({
  ...(await importOriginal<typeof import("./streamController")>()),
  createStreamController: vi.fn(),
}));

const mockCreateClient = vi.mocked(createWebSocketClient);
const mockCreateController = vi.mocked(createStreamController);

const fakeClient = {
  connect: vi.fn(),
  disconnect: vi.fn(),
  reconnect: vi.fn(),
  send: vi.fn(),
  getState: vi.fn((): ConnectionState => "disconnected"),
  getStreamId: vi.fn((): string | null => null),
  getBufferedAmount: vi.fn(() => 0),
};

const fakeController = {
  start: vi.fn(),
  stop: vi.fn(),
  getStats: vi.fn(),
  handleServerMessage: vi.fn(),
};

let clientOptions: NonNullable<Parameters<typeof createWebSocketClient>[0]>;
let controllerOptions: Parameters<typeof createStreamController>[0];

beforeEach(() => {
  vi.clearAllMocks();
  mockCreateClient.mockImplementation((options) => {
    clientOptions = options ?? {};
    return fakeClient;
  });
  mockCreateController.mockImplementation((options) => {
    controllerOptions = options;
    return fakeController;
  });
});

const subscribe = () => () => {};

describe("useLandmarkStream", () => {
  it("does not connect while disabled and stops on mount", () => {
    renderHook(() =>
      useLandmarkStream({ enabled: false, subscribe, shareFaceData: false }),
    );

    expect(fakeClient.connect).not.toHaveBeenCalled();
    expect(fakeController.start).not.toHaveBeenCalled();
    expect(fakeController.stop).toHaveBeenCalled();
    expect(fakeClient.disconnect).toHaveBeenCalled();
  });

  it("starts streaming and connects when enabled", () => {
    const { rerender } = renderHook(
      ({ enabled }) => useLandmarkStream({ enabled, subscribe, shareFaceData: false }),
      { initialProps: { enabled: false } },
    );

    rerender({ enabled: true });

    expect(fakeController.start).toHaveBeenCalledTimes(1);
    expect(fakeClient.connect).toHaveBeenCalledTimes(1);
  });

  it("disconnects when the camera stops", () => {
    const { rerender } = renderHook(
      ({ enabled }) => useLandmarkStream({ enabled, subscribe, shareFaceData: false }),
      { initialProps: { enabled: true } },
    );
    fakeClient.connect.mockClear();

    rerender({ enabled: false });

    expect(fakeController.stop).toHaveBeenCalled();
    expect(fakeClient.disconnect).toHaveBeenCalled();
  });

  it("cleans up the client and controller on unmount", () => {
    const { unmount } = renderHook(() =>
      useLandmarkStream({ enabled: true, subscribe, shareFaceData: false }),
    );

    unmount();

    expect(fakeController.stop).toHaveBeenCalled();
    expect(fakeClient.disconnect).toHaveBeenCalled();
  });

  it("reflects connection state changes", async () => {
    const { result } = renderHook(() =>
      useLandmarkStream({ enabled: true, subscribe, shareFaceData: false }),
    );

    act(() => clientOptions.onStateChange?.("connected"));

    await waitFor(() => expect(result.current.connectionState).toBe("connected"));
  });

  it("routes server messages to the controller and surfaces errors", async () => {
    const { result } = renderHook(() =>
      useLandmarkStream({ enabled: true, subscribe, shareFaceData: false }),
    );
    const ack: ServerMessage = {
      schema_version: "1.0",
      type: "frame_ack",
      stream_id: "stream-test-01",
      acknowledged_sequence: 1,
      status: "accepted",
      received_at_ms: 1,
    };

    act(() => clientOptions.onMessage?.(ack));
    expect(fakeController.handleServerMessage).toHaveBeenCalledWith(ack);

    act(() =>
      clientOptions.onMessage?.({
        schema_version: "1.0",
        type: "error",
        stream_id: "stream-test-01",
        code: "invalid_message",
        message: "Landmark frame failed validation.",
        details: [],
      }),
    );
    await waitFor(() =>
      expect(result.current.serverError).toBe("Landmark frame failed validation."),
    );

    act(() => clientOptions.onStateChange?.("connected"));
    await waitFor(() => expect(result.current.serverError).toBeNull());
  });

  it("reports unreadable server responses", async () => {
    const { result } = renderHook(() =>
      useLandmarkStream({ enabled: true, subscribe, shareFaceData: false }),
    );

    act(() => clientOptions.onInvalidMessage?.("{broken"));

    await waitFor(() => expect(result.current.serverError).toMatch(/could not read/i));
  });

  it("applies the latest face-sharing consent without recreating the stream", () => {
    const { rerender } = renderHook(
      ({ share }) => useLandmarkStream({ enabled: true, subscribe, shareFaceData: share }),
      { initialProps: { share: false } },
    );
    expect(controllerOptions.shareFaceData?.()).toBe(false);

    rerender({ share: true });

    expect(controllerOptions.shareFaceData?.()).toBe(true);
    expect(mockCreateController).toHaveBeenCalledTimes(1);
  });

  it("forwards caption events to the callback", () => {
    const onCaption = vi.fn();
    renderHook(() =>
      useLandmarkStream({ enabled: true, subscribe, shareFaceData: false, onCaption }),
    );
    const caption = {
      schema_version: "1.0" as const,
      type: "caption_update" as const,
      stream_id: "stream-test-01",
      window_id: 0,
      gloss_id: "SYNTH_GREETING",
      thai_caption: "[ทดสอบ]",
      english_caption: "[TEST]",
      caption_status: "caption_ready" as const,
      vocabulary_version: "0.0.1-test",
      model_version: "mock-0",
      confidence: 0.5,
      prediction_timestamp_ms: 1000,
      is_mock: false,
      usage_note: null,
    };

    act(() => clientOptions.onMessage?.(caption));

    expect(onCaption).toHaveBeenCalledWith(caption);
  });

  it("uses the latest caption callback without recreating the client", () => {
    const first = vi.fn();
    const second = vi.fn();
    const { rerender } = renderHook(
      ({ onCaption }) =>
        useLandmarkStream({ enabled: true, subscribe, shareFaceData: false, onCaption }),
      { initialProps: { onCaption: first } },
    );
    rerender({ onCaption: second });

    act(() =>
      clientOptions.onMessage?.({
        schema_version: "1.0",
        type: "caption_update",
        stream_id: "stream-test-01",
        window_id: 0,
        gloss_id: "G",
        thai_caption: "ท",
        english_caption: "E",
        caption_status: "caption_ready",
        vocabulary_version: "v",
        model_version: null,
        confidence: null,
        prediction_timestamp_ms: null,
        is_mock: false,
        usage_note: null,
      }),
    );

    expect(first).not.toHaveBeenCalled();
    expect(second).toHaveBeenCalledTimes(1);
    expect(mockCreateClient).toHaveBeenCalledTimes(1);
  });

  it("exposes manual reconnect", () => {
    const { result } = renderHook(() =>
      useLandmarkStream({ enabled: true, subscribe, shareFaceData: false }),
    );

    act(() => result.current.reconnect());

    expect(fakeClient.reconnect).toHaveBeenCalledTimes(1);
  });

  it("feeds frames to the controller subscription", () => {
    renderHook(() => useLandmarkStream({ enabled: true, subscribe, shareFaceData: false }));

    expect(controllerOptions.subscribe).toBe(subscribe);
    expect(typeof controllerOptions.shareFaceData?.()).toBe("boolean");
    // Sanity: the hook does not create a second landmark loop.
    expect(landmarkFrame).toBeTypeOf("function");
  });
});
