import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import ConnectionStatus from "./ConnectionStatus";

describe("ConnectionStatus", () => {
  it("shows connecting and unknown model state initially", () => {
    render(<ConnectionStatus connection="connecting" modelStatus="unknown" />);

    expect(screen.getByText(/backend: connecting/i)).toBeInTheDocument();
    expect(screen.getByText(/recognition model: unknown/i)).toBeInTheDocument();
  });

  it("shows a connected backend with a not-configured model", () => {
    render(<ConnectionStatus connection="connected" modelStatus="not_configured" />);

    expect(screen.getByText(/backend: connected/i)).toBeInTheDocument();
    expect(screen.getByText(/recognition model: not configured/i)).toBeInTheDocument();
  });

  it("shows an unavailable backend", () => {
    render(<ConnectionStatus connection="unavailable" modelStatus="unknown" />);

    expect(screen.getByText(/backend: unavailable/i)).toBeInTheDocument();
  });

  it("shows a ready model independently from the connection", () => {
    render(<ConnectionStatus connection="connected" modelStatus="ready" />);

    expect(screen.getByText(/backend: connected/i)).toBeInTheDocument();
    expect(screen.getByText(/recognition model: ready/i)).toBeInTheDocument();
  });
});
