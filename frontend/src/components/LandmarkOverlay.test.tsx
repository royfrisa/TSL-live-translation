import { act, render } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import LandmarkOverlay from "./LandmarkOverlay";
import { drawLandmarkOverlay } from "../mediapipe/overlayDrawing";
import type { LandmarkFrame } from "../mediapipe/types";
import { landmarkFrame } from "../test/landmarkFixtures";

vi.mock("../mediapipe/overlayDrawing", () => ({ drawLandmarkOverlay: vi.fn() }));

const mockDraw = vi.mocked(drawLandmarkOverlay);

describe("LandmarkOverlay", () => {
  it("subscribes on mount and unsubscribes on unmount", () => {
    const unsubscribe = vi.fn();
    const subscribe = vi.fn(() => unsubscribe);
    const { unmount } = render(<LandmarkOverlay subscribe={subscribe} showFace={false} />);

    expect(subscribe).toHaveBeenCalledTimes(1);
    unmount();
    expect(unsubscribe).toHaveBeenCalledTimes(1);
  });

  it("draws every frame it receives", () => {
    let listener: ((frame: LandmarkFrame) => void) | undefined;
    const subscribe = vi.fn((next: (frame: LandmarkFrame) => void) => {
      listener = next;
      return () => {};
    });
    render(<LandmarkOverlay subscribe={subscribe} showFace />);
    const frame = landmarkFrame();

    act(() => listener?.(frame));

    expect(mockDraw).toHaveBeenCalledWith(expect.any(HTMLCanvasElement), frame, {
      showFace: true,
    });
  });

  it("renders a decorative canvas", () => {
    const { container } = render(
      <LandmarkOverlay subscribe={() => () => {}} showFace={false} />,
    );

    const canvas = container.querySelector("canvas");
    expect(canvas).not.toBeNull();
    expect(canvas).toHaveAttribute("aria-hidden", "true");
  });
});
