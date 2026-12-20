import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import LandmarkStatus from "./LandmarkStatus";
import type { LandmarkStats, LandmarkSummary } from "../mediapipe/types";

const EMPTY_STATS: LandmarkStats = {
  initMs: {},
  averageLatencyMs: null,
  fps: 0,
  processedFrames: 0,
  handDetectionRate: null,
  poseDetectionRate: null,
  faceDetectionRate: null,
  device: { userAgent: "test", platform: "test" },
};

const SUMMARY: LandmarkSummary = {
  frameId: 3,
  timestampMs: 1000,
  handCount: 2,
  handedness: ["Left", "Right"],
  poseDetected: true,
  faceDetected: false,
  latencyMs: 18,
};

describe("LandmarkStatus", () => {
  it("explains that extraction waits for the camera when disabled", () => {
    render(
      <LandmarkStatus
        enabled={false}
        modelStatuses={{ hand: "disabled", pose: "disabled", face: "disabled" }}
        summary={null}
        stats={EMPTY_STATS}
      />,
    );

    expect(screen.getByText(/starts when the camera is running/i)).toBeInTheDocument();
  });

  it("shows per-model status badges", () => {
    render(
      <LandmarkStatus
        enabled
        modelStatuses={{ hand: "ready", pose: "loading", face: "error" }}
        summary={null}
        stats={EMPTY_STATS}
      />,
    );

    expect(screen.getByText(/hand: ready/i)).toBeInTheDocument();
    expect(screen.getByText(/pose: loading/i)).toBeInTheDocument();
    expect(screen.getByText(/face: failed/i)).toBeInTheDocument();
  });

  it("shows the waiting state before the first frame", () => {
    render(
      <LandmarkStatus
        enabled
        modelStatuses={{ hand: "ready", pose: "ready", face: "disabled" }}
        summary={null}
        stats={EMPTY_STATS}
      />,
    );

    expect(screen.getByText(/waiting for the first processed frame/i)).toBeInTheDocument();
  });

  it("shows detection counts from the latest summary", () => {
    render(
      <LandmarkStatus
        enabled
        modelStatuses={{ hand: "ready", pose: "ready", face: "disabled" }}
        summary={SUMMARY}
        stats={EMPTY_STATS}
      />,
    );

    expect(screen.getByText(/hands: 2 · pose: detected · face: not detected/i)).toBeInTheDocument();
  });

  it("shows measured performance once frames were processed", () => {
    render(
      <LandmarkStatus
        enabled
        modelStatuses={{ hand: "ready", pose: "ready", face: "disabled" }}
        summary={SUMMARY}
        stats={{ ...EMPTY_STATS, fps: 14, averageLatencyMs: 22.6, processedFrames: 42 }}
      />,
    );

    expect(screen.getByText(/14 fps · 23 ms avg latency · 42 frames processed/i)).toBeInTheDocument();
  });
});
