import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import CameraPreview from "./CameraPreview";

function renderPreview(status: "idle" | "active" | "error" = "idle") {
  const videoRef = { current: null as HTMLVideoElement | null };
  const state =
    status === "active"
      ? ({ status: "active", deviceId: "cam-a" } as const)
      : status === "error"
        ? ({ status: "error", error: "permission_denied" } as const)
        : ({ status: "idle" } as const);
  const view = render(<CameraPreview videoRef={videoRef} state={state} />);
  return { videoRef, ...view };
}

describe("CameraPreview", () => {
  it("renders a muted, inline video element and attaches the ref", () => {
    const { videoRef } = renderPreview();

    const video = screen.getByLabelText(/camera preview/i) as HTMLVideoElement;
    expect(video.tagName).toBe("VIDEO");
    expect(video.muted).toBe(true);
    expect(video.autoplay).toBe(true);
    expect(videoRef.current).toBe(video);
  });

  it("shows a placeholder while the camera is off", () => {
    renderPreview("idle");

    expect(screen.getByText(/camera preview will appear here/i)).toBeInTheDocument();
  });

  it("hides the placeholder while active", () => {
    renderPreview("active");

    expect(screen.queryByText(/camera preview will appear here/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/unavailable/i)).not.toBeInTheDocument();
  });

  it("shows an unavailable placeholder on error", () => {
    renderPreview("error");

    expect(screen.getByText(/camera preview is unavailable/i)).toBeInTheDocument();
  });
});
