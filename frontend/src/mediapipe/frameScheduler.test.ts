import { afterEach, describe, expect, it, vi } from "vitest";

import { createFrameSource, shouldProcessFrame } from "./frameScheduler";
import type { FrameDecisionInput } from "./frameScheduler";

function decision(overrides: Partial<FrameDecisionInput> = {}): FrameDecisionInput {
  return {
    paused: false,
    ended: false,
    readyState: 2,
    mediaTime: 1,
    currentTime: 1,
    lastMediaTime: null,
    lastProcessedAt: 0,
    now: 1000,
    minIntervalMs: 66,
    inFlight: false,
    hasLandmarker: true,
    ...overrides,
  };
}

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("shouldProcessFrame", () => {
  it("processes a new frame when everything is ready", () => {
    expect(shouldProcessFrame(decision())).toBe(true);
  });

  it.each([
    ["paused", { paused: true }],
    ["ended", { ended: true }],
    ["no current data", { readyState: 1 }],
    ["no landmarker", { hasLandmarker: false }],
    ["inference in flight", { inFlight: true }],
    ["throttled", { now: 1010, lastProcessedAt: 1000 }],
    ["duplicate media time", { mediaTime: 5, lastMediaTime: 5 }],
  ])("skips when %s", (_label, overrides) => {
    expect(shouldProcessFrame(decision(overrides))).toBe(false);
  });

  it("uses currentTime when mediaTime is unavailable", () => {
    expect(
      shouldProcessFrame(decision({ mediaTime: null, currentTime: 3, lastMediaTime: 3 })),
    ).toBe(false);
    expect(
      shouldProcessFrame(decision({ mediaTime: null, currentTime: 4, lastMediaTime: 3 })),
    ).toBe(true);
  });
});

describe("createFrameSource", () => {
  it("uses requestVideoFrameCallback when available", () => {
    let stored: ((now: number, metadata: { mediaTime: number }) => void) | undefined;
    const video = {
      requestVideoFrameCallback: vi.fn((callback) => {
        stored = callback;
        return 7;
      }),
      cancelVideoFrameCallback: vi.fn(),
    } as unknown as HTMLVideoElement;
    const received = vi.fn();

    const source = createFrameSource(video);
    const handle = source.request(received);
    stored?.(123, { mediaTime: 4.5 });
    source.cancel(handle);

    expect(handle).toBe(7);
    expect(received).toHaveBeenCalledWith(123, 4.5);
    expect(video.cancelVideoFrameCallback).toHaveBeenCalledWith(7);
  });

  it("falls back to requestAnimationFrame", () => {
    const raf = vi.fn((callback: FrameRequestCallback) => {
      callback(250);
      return 3;
    });
    const cancel = vi.fn();
    vi.stubGlobal("requestAnimationFrame", raf);
    vi.stubGlobal("cancelAnimationFrame", cancel);
    const video = {} as HTMLVideoElement;
    const received = vi.fn();

    const source = createFrameSource(video);
    const handle = source.request(received);
    source.cancel(handle);

    expect(received).toHaveBeenCalledWith(250, null);
    expect(cancel).toHaveBeenCalledWith(3);
  });
});
