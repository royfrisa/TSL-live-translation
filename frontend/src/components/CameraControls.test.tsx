import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import CameraControls from "./CameraControls";
import type { CameraDevice, CameraState } from "../camera/cameraTypes";

interface RenderOptions {
  state?: CameraState;
  devices?: CameraDevice[];
  selectedDeviceId?: string | null;
}

function renderControls({
  state = { status: "idle" },
  devices = [],
  selectedDeviceId = null,
}: RenderOptions = {}) {
  const handlers = {
    onStart: vi.fn(),
    onStop: vi.fn(),
    onRetry: vi.fn(),
    onSwitch: vi.fn(),
    onSelectDevice: vi.fn(),
  };
  render(
    <CameraControls
      state={state}
      devices={devices}
      selectedDeviceId={selectedDeviceId}
      {...handlers}
    />,
  );
  return handlers;
}

const TWO_DEVICES: CameraDevice[] = [
  { deviceId: "cam-a", label: "Front camera" },
  { deviceId: "cam-b", label: "Back camera" },
];

describe("CameraControls", () => {
  it("starts idle with Start enabled and Stop disabled", () => {
    const handlers = renderControls();

    const start = screen.getByRole("button", { name: /start camera/i });
    const stop = screen.getByRole("button", { name: /stop camera/i });

    expect(start).toBeEnabled();
    expect(stop).toBeDisabled();
    fireEvent.click(start);
    expect(handlers.onStart).toHaveBeenCalledTimes(1);
  });

  it("disables Start while requesting permission and allows cancelling", () => {
    renderControls({ state: { status: "requesting_permission" } });

    expect(screen.getByRole("button", { name: /start camera/i })).toBeDisabled();
    expect(screen.getByRole("button", { name: /stop camera/i })).toBeEnabled();
  });

  it("shows Stop while the camera is active", () => {
    const handlers = renderControls({ state: { status: "active", deviceId: "cam-a" } });

    const stop = screen.getByRole("button", { name: /stop camera/i });
    expect(stop).toBeEnabled();
    fireEvent.click(stop);
    expect(handlers.onStop).toHaveBeenCalledTimes(1);
  });

  it("offers Retry after a recoverable error", () => {
    const handlers = renderControls({ state: { status: "error", error: "permission_denied" } });

    fireEvent.click(screen.getByRole("button", { name: /retry camera/i }));
    expect(handlers.onRetry).toHaveBeenCalledTimes(1);
  });

  it("does not offer Retry when the browser is unsupported", () => {
    renderControls({ state: { status: "error", error: "unsupported" } });

    expect(screen.queryByRole("button", { name: /retry camera/i })).not.toBeInTheDocument();
  });

  it("hides switching controls when only one camera exists", () => {
    renderControls({
      state: { status: "active", deviceId: "cam-a" },
      devices: [TWO_DEVICES[0]],
      selectedDeviceId: "cam-a",
    });

    expect(screen.queryByRole("button", { name: /switch camera/i })).not.toBeInTheDocument();
    expect(screen.queryByRole("combobox")).not.toBeInTheDocument();
  });

  it("shows a selector and switch action when multiple cameras exist", () => {
    const handlers = renderControls({
      state: { status: "active", deviceId: "cam-a" },
      devices: TWO_DEVICES,
      selectedDeviceId: "cam-a",
    });

    const select = screen.getByRole("combobox", { name: /camera device/i });
    expect(select).toHaveValue("cam-a");
    expect(screen.getAllByRole("option")).toHaveLength(2);

    fireEvent.change(select, { target: { value: "cam-b" } });
    expect(handlers.onSelectDevice).toHaveBeenCalledWith("cam-b");

    fireEvent.click(screen.getByRole("button", { name: /switch camera/i }));
    expect(handlers.onSwitch).toHaveBeenCalledTimes(1);
  });

  it("hides the selector while switching", () => {
    renderControls({
      state: { status: "switching", deviceId: "cam-b" },
      devices: TWO_DEVICES,
      selectedDeviceId: "cam-b",
    });

    expect(screen.queryByRole("combobox")).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: /stop camera/i })).toBeEnabled();
  });
});
