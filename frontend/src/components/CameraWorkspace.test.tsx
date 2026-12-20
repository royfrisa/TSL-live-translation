import { render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import CameraWorkspace from "./CameraWorkspace";
import { restoreMediaDevices, stubMediaDevices } from "../test/cameraMocks";

afterEach(() => {
  restoreMediaDevices();
});

describe("CameraWorkspace", () => {
  it("renders framing guidance around the camera preview", () => {
    render(<CameraWorkspace />);

    expect(
      screen.getByRole("heading", { name: /camera workspace/i }),
    ).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /start camera/i })).toBeInTheDocument();
    expect(screen.getByLabelText(/camera preview/i)).toBeInTheDocument();
    expect(screen.getByText(/keep your hands inside the frame/i)).toBeInTheDocument();
  });

  it("starts with the camera idle", () => {
    render(<CameraWorkspace />);

    expect(screen.getByText(/camera is off/i)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /stop camera/i })).toBeDisabled();
  });

  it("does not request camera permission on mount", () => {
    const mediaDevices = stubMediaDevices();

    render(<CameraWorkspace />);

    expect(mediaDevices.getUserMedia).not.toHaveBeenCalled();
  });
});
