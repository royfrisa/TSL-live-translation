import { act, renderHook, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { useLandmarks } from "./useLandmarks";
import {
  closeLandmarkerSet,
  createLandmarkerSet,
  detectLandmarks,
} from "./landmarkerAdapter";
import type { LandmarkerSetResult } from "./landmarkerAdapter";
import { handResult } from "../test/landmarkFixtures";

vi.mock("./landmarkerAdapter", async (importOriginal) => {
  const actual = await importOriginal<typeof import("./landmarkerAdapter")>();
  return {
    ...actual,
    createLandmarkerSet: vi.fn(),
    detectLandmarks: vi.fn(),
    closeLandmarkerSet: vi.fn(),
  };
});

// The real factories pull in the MediaPipe bundle; they are never used here.
vi.mock("./mediapipeLandmarkers", () => ({
  mediapipeFactories: { createHand: vi.fn(), createPose: vi.fn(), createFace: vi.fn() },
}));

const mockCreate = vi.mocked(createLandmarkerSet);
const mockDetect = vi.mocked(detectLandmarks);
const mockClose = vi.mocked(closeLandmarkerSet);

function setResult(overrides: Partial<LandmarkerSetResult> = {}): LandmarkerSetResult {
  return {
    handles: { hand: {} as never, pose: null, face: null },
    statuses: { hand: "ready", pose: "error", face: "disabled" },
    initMs: { hand: 10 },
    failures: { pose: "pose model failed" },
    ...overrides,
  };
}

interface VideoHarness {
  video: HTMLVideoElement;
  state: { paused: boolean; ended: boolean; readyState: number; currentTime: number };
  fireFrame: (now: number, mediaTime: number) => void;
  cancel: ReturnType<typeof vi.fn>;
}

function createVideo(): VideoHarness {
  const callbacks: Array<(now: number, metadata: { mediaTime: number }) => void> = [];
  const state = { paused: false, ended: false, readyState: 2, currentTime: 0 };
  const video = document.createElement("video");

  Object.defineProperty(video, "paused", { configurable: true, get: () => state.paused });
  Object.defineProperty(video, "ended", { configurable: true, get: () => state.ended });
  Object.defineProperty(video, "readyState", { configurable: true, get: () => state.readyState });
  Object.defineProperty(video, "currentTime", {
    configurable: true,
    get: () => state.currentTime,
  });
  Object.defineProperty(video, "videoWidth", { configurable: true, value: 640 });
  Object.defineProperty(video, "videoHeight", { configurable: true, value: 480 });

  const cancel = vi.fn();
  Object.defineProperty(video, "requestVideoFrameCallback", {
    configurable: true,
    value: vi.fn((callback: (now: number, metadata: { mediaTime: number }) => void) => {
      callbacks.push(callback);
      return callbacks.length;
    }),
  });
  Object.defineProperty(video, "cancelVideoFrameCallback", { configurable: true, value: cancel });

  return {
    video,
    state,
    fireFrame: (now, mediaTime) => {
      const callback = callbacks.shift();
      callback?.(now, { mediaTime });
    },
    cancel,
  };
}

beforeEach(() => {
  vi.resetAllMocks();
  mockCreate.mockResolvedValue(setResult());
  mockDetect.mockReturnValue({ results: { hand: handResult() }, errors: [] });
});

describe("useLandmarks", () => {
  it("does not initialize models while disabled", () => {
    const harness = createVideo();
    const videoRef = { current: harness.video };

    renderHook(() => useLandmarks(videoRef, { enabled: false, faceEnabled: false }));

    expect(mockCreate).not.toHaveBeenCalled();
  });

  it("initializes models when enabled and reports per-model status", async () => {
    const harness = createVideo();
    const videoRef = { current: harness.video };

    const { result } = renderHook(() =>
      useLandmarks(videoRef, { enabled: true, faceEnabled: false }),
    );

    await waitFor(() => expect(result.current.modelStatuses.hand).toBe("ready"));
    expect(mockCreate).toHaveBeenCalledWith(
      expect.objectContaining({ enableFace: false }),
    );
    expect(result.current.modelStatuses.pose).toBe("error");
    expect(result.current.modelStatuses.face).toBe("disabled");
    expect(result.current.stats.initMs).toEqual({ hand: 10 });
  });

  it("processes a frame once models are ready", async () => {
    const harness = createVideo();
    const videoRef = { current: harness.video };
    const { result } = renderHook(() =>
      useLandmarks(videoRef, { enabled: true, faceEnabled: false }),
    );
    await waitFor(() => expect(result.current.modelStatuses.hand).toBe("ready"));
    const handles = setResult().handles;

    act(() => harness.fireFrame(1000, 0));

    expect(mockDetect).toHaveBeenCalledWith(handles, harness.video, 1000);
    await waitFor(() => expect(result.current.summary?.handCount).toBe(1));
    expect(result.current.summary?.handedness).toEqual(["Left"]);
  });

  it("skips duplicate frames", async () => {
    const harness = createVideo();
    const videoRef = { current: harness.video };
    const { result } = renderHook(() =>
      useLandmarks(videoRef, { enabled: true, faceEnabled: false }),
    );
    await waitFor(() => expect(result.current.modelStatuses.hand).toBe("ready"));

    act(() => harness.fireFrame(1000, 1));
    act(() => harness.fireFrame(1100, 1));

    expect(mockDetect).toHaveBeenCalledTimes(1);
  });

  it("does not process while the video is paused", async () => {
    const harness = createVideo();
    harness.state.paused = true;
    const videoRef = { current: harness.video };
    const { result } = renderHook(() =>
      useLandmarks(videoRef, { enabled: true, faceEnabled: false }),
    );
    await waitFor(() => expect(result.current.modelStatuses.hand).toBe("ready"));

    act(() => harness.fireFrame(1000, 0));

    expect(mockDetect).not.toHaveBeenCalled();
  });

  it("throttles processing to the configured frame rate", async () => {
    const harness = createVideo();
    const videoRef = { current: harness.video };
    const { result } = renderHook(() =>
      useLandmarks(videoRef, { enabled: true, faceEnabled: false, maxFps: 10 }),
    );
    await waitFor(() => expect(result.current.modelStatuses.hand).toBe("ready"));

    act(() => harness.fireFrame(1000, 0));
    act(() => harness.fireFrame(1050, 1));
    act(() => harness.fireFrame(1100, 2));

    expect(mockDetect).toHaveBeenCalledTimes(2);
  });

  it("cancels the frame loop when disabled and closes the models", async () => {
    const harness = createVideo();
    const videoRef = { current: harness.video };
    const { result, rerender } = renderHook(
      ({ enabled }: { enabled: boolean }) =>
        useLandmarks(videoRef, { enabled, faceEnabled: false }),
      { initialProps: { enabled: true } },
    );
    await waitFor(() => expect(result.current.modelStatuses.hand).toBe("ready"));

    rerender({ enabled: false });

    expect(harness.cancel).toHaveBeenCalled();
    expect(mockClose).toHaveBeenCalled();
  });

  it("closes models and cancels the loop on unmount", async () => {
    const harness = createVideo();
    const videoRef = { current: harness.video };
    const { result, unmount } = renderHook(() =>
      useLandmarks(videoRef, { enabled: true, faceEnabled: false }),
    );
    await waitFor(() => expect(result.current.modelStatuses.hand).toBe("ready"));

    unmount();

    expect(mockClose).toHaveBeenCalled();
    expect(harness.cancel).toHaveBeenCalled();
  });

  it("re-initializes when the face option changes", async () => {
    const harness = createVideo();
    const videoRef = { current: harness.video };
    const { result, rerender } = renderHook(
      ({ faceEnabled }: { faceEnabled: boolean }) =>
        useLandmarks(videoRef, { enabled: true, faceEnabled }),
      { initialProps: { faceEnabled: false } },
    );
    await waitFor(() => expect(result.current.modelStatuses.hand).toBe("ready"));

    rerender({ faceEnabled: true });

    await waitFor(() => expect(mockCreate).toHaveBeenCalledTimes(2));
    expect(mockCreate).toHaveBeenLastCalledWith(
      expect.objectContaining({ enableFace: true }),
    );
    expect(mockClose).toHaveBeenCalled();
  });

  it("marks a model as failed when detection throws, keeping others alive", async () => {
    const harness = createVideo();
    const videoRef = { current: harness.video };
    mockDetect.mockReturnValueOnce({ results: {}, errors: ["hand"] });
    const { result } = renderHook(() =>
      useLandmarks(videoRef, { enabled: true, faceEnabled: false }),
    );
    await waitFor(() => expect(result.current.modelStatuses.hand).toBe("ready"));

    act(() => harness.fireFrame(1000, 0));

    expect(result.current.modelStatuses.hand).toBe("error");
    expect(mockClose).toHaveBeenCalledWith(
      expect.objectContaining({ hand: expect.anything() }),
    );
  });

  it("streams frames to subscribers and stops after unsubscribe", async () => {
    const harness = createVideo();
    const videoRef = { current: harness.video };
    const { result } = renderHook(() =>
      useLandmarks(videoRef, { enabled: true, faceEnabled: false }),
    );
    await waitFor(() => expect(result.current.modelStatuses.hand).toBe("ready"));
    const listener = vi.fn();
    const unsubscribe = result.current.subscribe(listener);

    act(() => harness.fireFrame(1000, 0));
    expect(listener).toHaveBeenCalledTimes(1);
    expect(listener.mock.calls[0][0].schemaVersion).toBe("tsl-landmarks-1");

    unsubscribe();
    act(() => harness.fireFrame(1200, 2));
    expect(listener).toHaveBeenCalledTimes(1);
  });
});
