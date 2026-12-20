import { describe, expect, it, vi } from "vitest";

import { computeCoverTransform, drawLandmarkOverlay } from "./overlayDrawing";
import { landmarkFrame, internalLandmark } from "../test/landmarkFixtures";

function fakeContext() {
  return {
    setTransform: vi.fn(),
    clearRect: vi.fn(),
    beginPath: vi.fn(),
    moveTo: vi.fn(),
    lineTo: vi.fn(),
    stroke: vi.fn(),
    arc: vi.fn(),
    fill: vi.fn(),
    strokeStyle: "",
    lineWidth: 0,
    fillStyle: "",
  };
}

function fakeCanvas(
  context: ReturnType<typeof fakeContext> | null,
  size: { width: number; height: number } = { width: 640, height: 480 },
): HTMLCanvasElement {
  return {
    width: 0,
    height: 0,
    clientWidth: size.width,
    clientHeight: size.height,
    getContext: vi.fn(() => context),
  } as unknown as HTMLCanvasElement;
}

describe("computeCoverTransform", () => {
  it("maps a matching aspect ratio one-to-one", () => {
    expect(computeCoverTransform(640, 480, 640, 480)).toEqual({
      scale: 1,
      offsetX: 0,
      offsetY: 0,
    });
  });

  it("crops vertically when the canvas is wider than the video", () => {
    expect(computeCoverTransform(640, 480, 1280, 480)).toEqual({
      scale: 2,
      offsetX: 0,
      offsetY: -240,
    });
  });

  it("crops horizontally when the canvas is taller than the video", () => {
    expect(computeCoverTransform(1280, 720, 640, 720)).toEqual({
      scale: 1,
      offsetX: -320,
      offsetY: 0,
    });
  });

  it("returns null for degenerate sizes", () => {
    expect(computeCoverTransform(0, 480, 640, 480)).toBeNull();
    expect(computeCoverTransform(640, 480, 0, 480)).toBeNull();
  });
});

describe("drawLandmarkOverlay", () => {
  it("sizes the canvas for the device pixel ratio and draws hands", () => {
    const context = fakeContext();
    const canvas = fakeCanvas(context);

    drawLandmarkOverlay(canvas, landmarkFrame(), { showFace: false });

    expect(canvas.width).toBe(640);
    expect(canvas.height).toBe(480);
    expect(context.clearRect).toHaveBeenCalledWith(0, 0, 640, 480);
    expect(context.stroke).toHaveBeenCalled();
    // 21 hand points plus the per-connection paths.
    expect(context.arc.mock.calls.length).toBeGreaterThanOrEqual(21);
  });

  it("draws sparse face points only when enabled", () => {
    const frame = landmarkFrame({
      face: {
        landmarks: Array.from({ length: 478 }, () => internalLandmark()),
        blendshapes: [],
        transformationMatrix: null,
      },
      detection: { handCount: 1, poseDetected: false, faceDetected: true },
    });
    const withoutFace = fakeContext();
    drawLandmarkOverlay(fakeCanvas(withoutFace), frame, { showFace: false });
    const withFace = fakeContext();
    drawLandmarkOverlay(fakeCanvas(withFace), frame, { showFace: true });

    expect(withFace.arc.mock.calls.length).toBeGreaterThan(withoutFace.arc.mock.calls.length);
  });

  it("draws pose connections for upper-body landmarks", () => {
    const context = fakeContext();
    const frame = landmarkFrame({
      hands: [],
      detection: { handCount: 0, poseDetected: true, faceDetected: false },
      pose: {
        landmarks: Array.from({ length: 33 }, () => internalLandmark({ x: 0.4, y: 0.4, visibility: 0.9 })),
        worldLandmarks: null,
      },
    });

    drawLandmarkOverlay(fakeCanvas(context), frame, { showFace: false });

    expect(context.moveTo).toHaveBeenCalled();
    expect(context.stroke).toHaveBeenCalled();
  });

  it("skips pose points with low visibility", () => {
    const context = fakeContext();
    const frame = landmarkFrame({
      hands: [],
      detection: { handCount: 0, poseDetected: true, faceDetected: false },
      pose: {
        landmarks: Array.from({ length: 33 }, () => internalLandmark({ visibility: 0.1 })),
        worldLandmarks: null,
      },
    });

    drawLandmarkOverlay(fakeCanvas(context), frame, { showFace: false });

    expect(context.moveTo).not.toHaveBeenCalled();
    expect(context.arc).not.toHaveBeenCalled();
  });

  it("does nothing without a 2D context", () => {
    expect(() => drawLandmarkOverlay(fakeCanvas(null), landmarkFrame(), { showFace: true })).not.toThrow();
  });

  it("does nothing when the canvas has no layout size", () => {
    const context = fakeContext();
    const canvas = fakeCanvas(context, { width: 0, height: 0 });

    drawLandmarkOverlay(canvas, landmarkFrame(), { showFace: false });

    expect(context.clearRect).not.toHaveBeenCalled();
  });
});
