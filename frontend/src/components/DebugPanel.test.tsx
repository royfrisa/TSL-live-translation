import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import DebugPanel from "./DebugPanel";
import type { LandmarkStats, LandmarkSummary } from "../mediapipe/types";
import { landmarkFrame } from "../test/landmarkFixtures";

const STATS: LandmarkStats = {
  initMs: { hand: 120, pose: 340 },
  averageLatencyMs: 21.4,
  fps: 13,
  processedFrames: 90,
  handDetectionRate: 0.8,
  poseDetectionRate: 0.6,
  faceDetectionRate: null,
  device: { userAgent: "TestAgent/1.0", platform: "TestOS" },
};

const SUMMARY: LandmarkSummary = {
  frameId: 7,
  timestampMs: 2000,
  handCount: 1,
  handedness: ["Right"],
  poseDetected: false,
  faceDetected: false,
  latencyMs: 19,
};

afterEach(() => {
  vi.restoreAllMocks();
  Reflect.deleteProperty(navigator, "clipboard");
});

describe("DebugPanel", () => {
  it("shows measured statistics and the latest summary", () => {
    render(<DebugPanel summary={SUMMARY} stats={STATS} getLatestFrame={() => null} />);

    expect(screen.getByText("120 ms")).toBeInTheDocument();
    expect(screen.getByText("340 ms")).toBeInTheDocument();
    expect(screen.getByText("21 ms")).toBeInTheDocument();
    expect(screen.getByText("13 fps")).toBeInTheDocument();
    expect(screen.getByText("80%")).toBeInTheDocument();
    expect(screen.getAllByText("n/a")).toHaveLength(2);
    expect(screen.getByLabelText(/latest landmark summary/i)).toHaveTextContent('"handCount": 1');
    expect(screen.getByText(/TestOS · TestAgent\/1.0/)).toBeInTheDocument();
  });

  it("disables copying until a frame exists", () => {
    render(<DebugPanel summary={null} stats={STATS} getLatestFrame={() => null} />);

    expect(screen.getByRole("button", { name: /copy latest frame json/i })).toBeDisabled();
  });

  it("copies the latest full frame JSON on demand", async () => {
    const writeText = vi.fn(async (text: string) => text);
    Object.defineProperty(navigator, "clipboard", {
      configurable: true,
      value: { writeText },
    });
    render(
      <DebugPanel summary={SUMMARY} stats={STATS} getLatestFrame={() => landmarkFrame()} />,
    );

    fireEvent.click(screen.getByRole("button", { name: /copy latest frame json/i }));

    await waitFor(() => expect(writeText).toHaveBeenCalledTimes(1));
    expect(writeText.mock.calls[0][0]).toContain('"schemaVersion": "tsl-landmarks-1"');
    expect(screen.getByRole("button", { name: /copied/i })).toBeInTheDocument();
  });
});
