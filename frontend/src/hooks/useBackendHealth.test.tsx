import { act, renderHook, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { useBackendHealth } from "./useBackendHealth";
import { fetchHealth, HealthCheckError } from "../services/healthService";
import type { HealthResponse } from "../types/api";

vi.mock("../services/healthService", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../services/healthService")>();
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
});

describe("useBackendHealth", () => {
  it("starts connecting and becomes connected with model status", async () => {
    mockFetchHealth.mockResolvedValueOnce(HEALTHY);

    const { result } = renderHook(() => useBackendHealth());
    expect(result.current.connection).toBe("connecting");

    await waitFor(() => expect(result.current.connection).toBe("connected"));
    expect(result.current.health).toEqual(HEALTHY);
    expect(result.current.modelStatus).toBe("not_configured");
    expect(result.current.errorKind).toBeNull();
  });

  it("marks the backend unavailable and keeps the error kind", async () => {
    mockFetchHealth.mockRejectedValueOnce(new HealthCheckError("timeout", "too slow"));

    const { result } = renderHook(() => useBackendHealth());

    await waitFor(() => expect(result.current.connection).toBe("unavailable"));
    expect(result.current.errorKind).toBe("timeout");
    expect(result.current.modelStatus).toBe("unknown");
    expect(result.current.health).toBeNull();
  });

  it("maps unexpected errors to a network failure", async () => {
    mockFetchHealth.mockRejectedValueOnce(new Error("boom"));

    const { result } = renderHook(() => useBackendHealth());

    await waitFor(() => expect(result.current.connection).toBe("unavailable"));
    expect(result.current.errorKind).toBe("network");
  });

  it("reports model ready independently from backend connectivity", async () => {
    mockFetchHealth.mockResolvedValueOnce({ ...HEALTHY, model: "baseline-v1" });

    const { result } = renderHook(() => useBackendHealth());

    await waitFor(() => expect(result.current.connection).toBe("connected"));
    expect(result.current.modelStatus).toBe("ready");
  });

  it("retry re-checks and recovers from a failure", async () => {
    mockFetchHealth
      .mockRejectedValueOnce(new HealthCheckError("network", "offline"))
      .mockResolvedValueOnce(HEALTHY);

    const { result } = renderHook(() => useBackendHealth());
    await waitFor(() => expect(result.current.connection).toBe("unavailable"));

    act(() => result.current.retry());
    expect(result.current.connection).toBe("connecting");

    await waitFor(() => expect(result.current.connection).toBe("connected"));
    expect(result.current.errorKind).toBeNull();
    expect(mockFetchHealth).toHaveBeenCalledTimes(2);
  });

  it("aborts the in-flight request on unmount", () => {
    let capturedSignal: AbortSignal | undefined;
    mockFetchHealth.mockImplementationOnce((options) => {
      capturedSignal = options?.signal;
      return new Promise<HealthResponse>(() => {});
    });

    const { unmount } = renderHook(() => useBackendHealth());
    expect(capturedSignal?.aborted).toBe(false);

    unmount();
    expect(capturedSignal?.aborted).toBe(true);
  });
});
