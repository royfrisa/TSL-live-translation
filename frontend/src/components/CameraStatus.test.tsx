import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import CameraStatus from "./CameraStatus";
import type { CameraErrorKind, CameraState } from "../camera/cameraTypes";

describe("CameraStatus", () => {
  it("shows the idle state", () => {
    render(<CameraStatus state={{ status: "idle" }} />);

    expect(screen.getByText("Camera off")).toBeInTheDocument();
    expect(screen.getByRole("status")).toHaveTextContent(/camera is off/i);
  });

  it("shows the permission request state", () => {
    render(<CameraStatus state={{ status: "requesting_permission" }} />);

    expect(screen.getByText(/requesting permission/i)).toBeInTheDocument();
    expect(screen.getByRole("status")).toHaveTextContent(/waiting for camera permission/i);
  });

  it("shows the active state and privacy note", () => {
    render(<CameraStatus state={{ status: "active", deviceId: "cam-a" }} />);

    expect(screen.getByText("Camera on")).toBeInTheDocument();
    expect(screen.getByRole("status")).toHaveTextContent(/stays on this device/i);
  });

  it("shows the switching state", () => {
    render(<CameraStatus state={{ status: "switching", deviceId: "cam-b" }} />);

    expect(screen.getByText(/switching camera/i, { selector: ".status" })).toBeInTheDocument();
  });

  it.each<[CameraErrorKind, RegExp]>([
    ["permission_denied", /camera permission denied/i],
    ["no_camera", /no camera found/i],
    ["unsupported", /camera not supported/i],
    ["camera_in_use", /camera unavailable/i],
    ["playback", /preview failed/i],
    ["device_lost", /camera disconnected/i],
  ])("shows a specific message for %s errors", (error, title) => {
    render(<CameraStatus state={{ status: "error", error }} />);

    expect(screen.getByText(title)).toBeInTheDocument();
    expect(screen.getByRole("status")).not.toBeEmptyDOMElement();
  });

  it("never shows contradictory statuses for one state", () => {
    const states: CameraState[] = [
      { status: "idle" },
      { status: "requesting_permission" },
      { status: "initializing" },
      { status: "switching", deviceId: null },
      { status: "active", deviceId: null },
      { status: "error", error: "unknown" },
    ];

    for (const state of states) {
      const { unmount } = render(<CameraStatus state={state} />);
      expect(document.querySelectorAll(".status")).toHaveLength(1);
      unmount();
    }
  });
});
