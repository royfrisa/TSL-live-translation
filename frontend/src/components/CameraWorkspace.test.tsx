import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import CameraWorkspace from "./CameraWorkspace";

describe("CameraWorkspace", () => {
  it("renders framing guidance around the preserved camera preview", () => {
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
});
