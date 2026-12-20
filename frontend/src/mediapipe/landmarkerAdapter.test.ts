import { describe, expect, it, vi } from "vitest";

import {
  closeLandmarkerSet,
  createLandmarkerSet,
  detectLandmarks,
} from "./landmarkerAdapter";
import type { LandmarkerFactories, LandmarkerHandles } from "./landmarkerAdapter";
import { handResult, poseResult } from "../test/landmarkFixtures";

const MODEL_URLS = {
  hand: "https://models.test/hand.task",
  pose: "https://models.test/pose.task",
  face: "https://models.test/face.task",
};

function fakeHandle() {
  return { detectForVideo: vi.fn(), close: vi.fn() };
}

function makeFactories(overrides: Partial<LandmarkerFactories> = {}): LandmarkerFactories {
  return {
    createHand: vi.fn(async () => fakeHandle()) as never,
    createPose: vi.fn(async () => fakeHandle()) as never,
    createFace: vi.fn(async () => fakeHandle()) as never,
    ...overrides,
  };
}

describe("createLandmarkerSet", () => {
  it("loads hand, pose and face models independently", async () => {
    const factories = makeFactories();

    const result = await createLandmarkerSet({
      modelUrls: MODEL_URLS,
      enableFace: true,
      factories,
    });

    expect(result.statuses).toEqual({ hand: "ready", pose: "ready", face: "ready" });
    expect(result.handles.hand).not.toBeNull();
    expect(result.handles.pose).not.toBeNull();
    expect(result.handles.face).not.toBeNull();
    expect(result.failures).toEqual({});
    for (const model of ["hand", "pose", "face"] as const) {
      expect(result.initMs[model]).toBeGreaterThanOrEqual(0);
    }
    expect(factories.createHand).toHaveBeenCalledWith({ modelAssetPath: MODEL_URLS.hand });
    expect(factories.createPose).toHaveBeenCalledWith({ modelAssetPath: MODEL_URLS.pose });
    expect(factories.createFace).toHaveBeenCalledWith({ modelAssetPath: MODEL_URLS.face });
  });

  it("does not create the face model when face is disabled", async () => {
    const factories = makeFactories();

    const result = await createLandmarkerSet({
      modelUrls: MODEL_URLS,
      enableFace: false,
      factories,
    });

    expect(result.statuses.face).toBe("disabled");
    expect(result.handles.face).toBeNull();
    expect(factories.createFace).not.toHaveBeenCalled();
  });

  it("keeps other models working when one fails to load", async () => {
    const factories = makeFactories({
      createPose: vi.fn(async () => {
        throw new Error("Failed to fetch pose model");
      }) as never,
    });

    const result = await createLandmarkerSet({
      modelUrls: MODEL_URLS,
      enableFace: true,
      factories,
    });

    expect(result.statuses).toEqual({ hand: "ready", pose: "error", face: "ready" });
    expect(result.handles.pose).toBeNull();
    expect(result.handles.hand).not.toBeNull();
    expect(result.failures.pose).toBe("Failed to fetch pose model");
    expect(result.initMs.pose).toBeUndefined();
  });

  it("survives every model failing", async () => {
    const failing = vi.fn(async () => {
      throw new Error("wasm init failed");
    });
    const factories = makeFactories({
      createHand: failing as never,
      createPose: failing as never,
      createFace: failing as never,
    });

    const result = await createLandmarkerSet({
      modelUrls: MODEL_URLS,
      enableFace: true,
      factories,
    });

    expect(result.statuses).toEqual({ hand: "error", pose: "error", face: "error" });
    expect(result.handles).toEqual({ hand: null, pose: null, face: null });
    expect(Object.keys(result.failures)).toEqual(["hand", "pose", "face"]);
  });

  it("contained invalid model configuration as a per-model error", async () => {
    const factories = makeFactories({
      createHand: vi.fn(async (options: { modelAssetPath: string }) => {
        if (!options.modelAssetPath) throw new Error("modelAssetPath is required");
        return fakeHandle();
      }) as never,
    });

    const result = await createLandmarkerSet({
      modelUrls: { ...MODEL_URLS, hand: "" },
      enableFace: false,
      factories,
    });

    expect(result.statuses.hand).toBe("error");
    expect(result.failures.hand).toBe("modelAssetPath is required");
  });

  it("returns a fresh set on repeated initialization", async () => {
    const factories = makeFactories();
    const options = { modelUrls: MODEL_URLS, enableFace: false, factories };

    const first = await createLandmarkerSet(options);
    const second = await createLandmarkerSet(options);

    expect(first.handles.hand).not.toBe(second.handles.hand);
    expect(factories.createHand).toHaveBeenCalledTimes(2);
  });
});

describe("detectLandmarks", () => {
  it("runs each available model and returns their results", () => {
    const hand = { detectForVideo: vi.fn(() => handResult()) };
    const pose = { detectForVideo: vi.fn(() => poseResult()) };
    const handles = { hand, pose, face: null } as unknown as LandmarkerHandles;
    const video = {} as HTMLVideoElement;

    const outcome = detectLandmarks(handles, video, 123);

    expect(outcome.errors).toEqual([]);
    expect(outcome.results.hand).toBeDefined();
    expect(outcome.results.pose).toBeDefined();
    expect(outcome.results.face).toBeUndefined();
    expect(hand.detectForVideo).toHaveBeenCalledWith(video, 123);
    expect(pose.detectForVideo).toHaveBeenCalledWith(video, 123);
  });

  it("isolates a failing model from the others", () => {
    const hand = {
      detectForVideo: vi.fn(() => {
        throw new Error("hand graph failed");
      }),
    };
    const pose = { detectForVideo: vi.fn(() => poseResult()) };
    const handles = { hand, pose, face: null } as unknown as LandmarkerHandles;

    const outcome = detectLandmarks(handles, {} as HTMLVideoElement, 1);

    expect(outcome.errors).toEqual(["hand"]);
    expect(outcome.results.hand).toBeUndefined();
    expect(outcome.results.pose).toBeDefined();
  });

  it("returns empty results when no model is available", () => {
    const outcome = detectLandmarks({ hand: null, pose: null, face: null }, {} as HTMLVideoElement, 1);

    expect(outcome).toEqual({ results: {}, errors: [] });
  });
});

describe("closeLandmarkerSet", () => {
  it("closes every handle and clears them", () => {
    const hand = fakeHandle();
    const pose = fakeHandle();
    const face = fakeHandle();
    const handles = { hand, pose, face } as unknown as LandmarkerHandles;

    closeLandmarkerSet(handles);

    expect(hand.close).toHaveBeenCalledTimes(1);
    expect(pose.close).toHaveBeenCalledTimes(1);
    expect(face.close).toHaveBeenCalledTimes(1);
    expect(handles).toEqual({ hand: null, pose: null, face: null });
  });

  it("tolerates already-closed handles and can be called twice", () => {
    const hand = { close: vi.fn(() => { throw new Error("already closed"); }) };
    const handles = { hand, pose: null, face: null } as unknown as LandmarkerHandles;

    expect(() => closeLandmarkerSet(handles)).not.toThrow();
    expect(() => closeLandmarkerSet(handles)).not.toThrow();
    expect(handles.hand).toBeNull();
  });
});
