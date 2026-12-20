import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import App from "./App";
import { fetchHealth, HealthCheckError } from "./services/healthService";
import type { HealthResponse } from "./types/api";

vi.mock("./services/healthService", async (importOriginal) => {
  const actual = await importOriginal<typeof import("./services/healthService")>();
  return { ...actual, fetchHealth: vi.fn() };
});

const mockFetchHealth = vi.mocked(fetchHealth);

const HEALTHY: HealthResponse = {
  status: "ok",
  service: "tsl-caption-api",
  version: "0.1.0",
  environment: "test",
  model: "not_configured",
};

beforeEach(() => {
  mockFetchHealth.mockReset();
  mockFetchHealth.mockResolvedValue(HEALTHY);
});

describe("App", () => {
  it("renders the application heading and shell", () => {
    render(<App />);

    expect(
      screen.getByRole("heading", { level: 1, name: "TSL Live Translation" }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("heading", { name: /camera workspace/i }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("heading", { name: /bilingual captions/i }),
    ).toBeInTheDocument();
  });

  it("shows the initial connecting state", () => {
    mockFetchHealth.mockImplementationOnce(() => new Promise<HealthResponse>(() => {}));

    render(<App />);

    expect(screen.getByText(/backend: connecting/i)).toBeInTheDocument();
    expect(screen.getByText(/recognition model: unknown/i)).toBeInTheDocument();
  });

  it("shows a connected backend with its versions", async () => {
    render(<App />);

    expect(await screen.findByText(/backend: connected/i)).toBeInTheDocument();
    expect(screen.getByText(/recognition model: not configured/i)).toBeInTheDocument();
    expect(screen.getByText("v0.1.0")).toBeInTheDocument();
    expect(screen.getByText("API v0.1.0")).toBeInTheDocument();
  });

  it("keeps the backend connected when the model is not configured", async () => {
    render(<App />);

    expect(await screen.findByText(/backend: connected/i)).toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    expect(screen.getByText(/recognition is not active/i)).toBeInTheDocument();
  });

  it("shows a ready model without the inactive notice", async () => {
    mockFetchHealth.mockResolvedValueOnce({ ...HEALTHY, model: "baseline-v1" });

    render(<App />);

    expect(await screen.findByText(/recognition model: ready/i)).toBeInTheDocument();
    expect(screen.getByText(/backend: connected/i)).toBeInTheDocument();
    expect(screen.queryByText(/recognition is not active/i)).not.toBeInTheDocument();
  });

  it("shows an unavailable backend with a retry action", async () => {
    mockFetchHealth.mockRejectedValueOnce(new HealthCheckError("network", "offline"));

    render(<App />);

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent(/backend unavailable/i);
    expect(alert).toHaveTextContent(/cannot reach the backend service/i);
    expect(screen.getByRole("button", { name: /retry connection/i })).toBeInTheDocument();
    expect(screen.getByText(/backend: unavailable/i)).toBeInTheDocument();
  });

  it("explains a backend timeout", async () => {
    mockFetchHealth.mockRejectedValueOnce(new HealthCheckError("timeout", "too slow"));

    render(<App />);

    expect(await screen.findByText(/did not respond in time/i)).toBeInTheDocument();
  });

  it("explains an invalid backend response", async () => {
    mockFetchHealth.mockRejectedValueOnce(
      new HealthCheckError("invalid_response", "bad payload"),
    );

    render(<App />);

    expect(
      await screen.findByText(/response the app could not understand/i),
    ).toBeInTheDocument();
  });

  it("retry updates the connection status after recovery", async () => {
    mockFetchHealth
      .mockRejectedValueOnce(new HealthCheckError("network", "offline"))
      .mockResolvedValueOnce(HEALTHY);

    render(<App />);
    await screen.findByRole("alert");

    fireEvent.click(screen.getByRole("button", { name: /retry connection/i }));

    await waitFor(() =>
      expect(screen.getByText(/backend: connected/i)).toBeInTheDocument(),
    );
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    expect(mockFetchHealth).toHaveBeenCalledTimes(2);
  });

  it("shows Thai and English caption placeholders without fabricated captions", () => {
    render(<App />);

    expect(screen.getByRole("heading", { name: /thai caption/i })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: /english caption/i })).toBeInTheDocument();
    expect(
      screen.getAllByText(/sign recognition is not configured yet/i),
    ).toHaveLength(2);
  });

  it("keeps camera and captions in one responsive main region", () => {
    render(<App />);

    const main = screen.getByRole("main");
    expect(
      within(main).getByRole("heading", { name: /camera workspace/i }),
    ).toBeInTheDocument();
    expect(
      within(main).getByRole("heading", { name: /bilingual captions/i }),
    ).toBeInTheDocument();
  });

  it("shows a prototype disclaimer", () => {
    render(<App />);

    expect(screen.getByText(/prototype only/i)).toBeInTheDocument();
  });
});
