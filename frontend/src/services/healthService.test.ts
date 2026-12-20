import { afterEach, describe, expect, it, vi } from "vitest";

import {
  buildHealthUrl,
  DEFAULT_API_BASE_URL,
  fetchHealth,
  getApiBaseUrl,
  isHealthResponse,
  HealthCheckError,
} from "./healthService";

const HEALTHY_PAYLOAD = {
  status: "ok",
  service: "tsl-caption-api",
  version: "0.1.0",
  environment: "development",
  model: "not_configured",
};

function jsonResponse(
  payload: unknown,
  init: { ok?: boolean; status?: number; jsonError?: Error } = {},
): Response {
  const { ok = true, status = 200, jsonError } = init;
  return {
    ok,
    status,
    json: async () => {
      if (jsonError) throw jsonError;
      return payload;
    },
  } as unknown as Response;
}

function fetchReturning(response: Response) {
  return vi.fn(async () => response);
}

/** fetch mock that never settles until its AbortSignal fires. */
function hangingFetch() {
  return vi.fn(
    (_url: string, init?: RequestInit) =>
      new Promise<Response>((_resolve, reject) => {
        const signal = init?.signal;
        const rejectAborted = () => reject(new DOMException("Aborted", "AbortError"));
        if (signal?.aborted) {
          rejectAborted();
          return;
        }
        signal?.addEventListener("abort", rejectAborted);
      }),
  );
}

afterEach(() => {
  vi.unstubAllEnvs();
  vi.useRealTimers();
  vi.restoreAllMocks();
});

describe("getApiBaseUrl", () => {
  it("falls back to the local backend when VITE_API_BASE_URL is empty", () => {
    vi.stubEnv("VITE_API_BASE_URL", "");
    expect(getApiBaseUrl()).toBe(DEFAULT_API_BASE_URL);
  });

  it("uses VITE_API_BASE_URL when configured, trimming whitespace", () => {
    vi.stubEnv("VITE_API_BASE_URL", " http://api.example.test:9000 ");
    expect(getApiBaseUrl()).toBe("http://api.example.test:9000");
  });
});

describe("buildHealthUrl", () => {
  it.each([
    ["http://127.0.0.1:8000", "http://127.0.0.1:8000/api/health"],
    ["http://127.0.0.1:8000/", "http://127.0.0.1:8000/api/health"],
    ["http://127.0.0.1:8000///", "http://127.0.0.1:8000/api/health"],
    ["https://api.example.org/prefix", "https://api.example.org/prefix/api/health"],
    ["https://api.example.org/prefix/", "https://api.example.org/prefix/api/health"],
  ])("joins %s correctly", (base, expected) => {
    expect(buildHealthUrl(base)).toBe(expected);
  });

  it("drops query strings and fragments from the base URL", () => {
    expect(buildHealthUrl("http://api.test:8000?debug=1#frag")).toBe(
      "http://api.test:8000/api/health",
    );
  });

  it("rejects a relative or malformed base URL", () => {
    for (const base of ["/api", "not a url", "localhost:8000"]) {
      expect(() => buildHealthUrl(base)).toThrowError(
        expect.objectContaining({ name: "HealthCheckError", kind: "configuration" }),
      );
    }
  });

  it("rejects non-http(s) base URLs", () => {
    expect(() => buildHealthUrl("ftp://example.org")).toThrowError(
      expect.objectContaining({ kind: "configuration" }),
    );
  });
});

describe("isHealthResponse", () => {
  it("accepts a well-formed payload, including unknown extra fields", () => {
    expect(isHealthResponse(HEALTHY_PAYLOAD)).toBe(true);
    expect(isHealthResponse({ ...HEALTHY_PAYLOAD, future_field: 1 })).toBe(true);
  });

  it.each([
    ["null", null],
    ["array", []],
    ["missing status", { ...HEALTHY_PAYLOAD, status: undefined }],
    ["wrong status", { ...HEALTHY_PAYLOAD, status: "degraded" }],
    ["empty service", { ...HEALTHY_PAYLOAD, service: "" }],
    ["numeric version", { ...HEALTHY_PAYLOAD, version: 1 }],
    ["unknown environment", { ...HEALTHY_PAYLOAD, environment: "staging" }],
    ["missing model", { ...HEALTHY_PAYLOAD, model: undefined }],
    ["empty model", { ...HEALTHY_PAYLOAD, model: "" }],
  ])("rejects %s", (_label, value) => {
    expect(isHealthResponse(value)).toBe(false);
  });
});

describe("fetchHealth", () => {
  it("returns a validated health response from the correct URL", async () => {
    const fetchImpl = fetchReturning(jsonResponse(HEALTHY_PAYLOAD));

    const health = await fetchHealth({
      baseUrl: "http://api.test:8000/",
      fetchImpl: fetchImpl as unknown as typeof fetch,
    });

    expect(health).toEqual(HEALTHY_PAYLOAD);
    expect(fetchImpl).toHaveBeenCalledTimes(1);
    expect(fetchImpl).toHaveBeenCalledWith(
      "http://api.test:8000/api/health",
      expect.objectContaining({
        method: "GET",
        headers: { Accept: "application/json" },
      }),
    );
  });

  it("accepts a configured model without marking the backend unhealthy", async () => {
    const payload = { ...HEALTHY_PAYLOAD, model: "baseline-v1" };
    const fetchImpl = fetchReturning(jsonResponse(payload));

    await expect(
      fetchHealth({ baseUrl: "http://api.test", fetchImpl: fetchImpl as unknown as typeof fetch }),
    ).resolves.toEqual(payload);
  });

  it("reports a network failure when the backend cannot be reached", async () => {
    const fetchImpl = vi.fn(async () => {
      throw new TypeError("Failed to fetch");
    });

    await expect(
      fetchHealth({ baseUrl: "http://api.test", fetchImpl: fetchImpl as unknown as typeof fetch }),
    ).rejects.toMatchObject({ name: "HealthCheckError", kind: "network" });
  });

  it.each([404, 500])("reports an HTTP %i error with its status", async (status) => {
    const fetchImpl = fetchReturning(jsonResponse({ error: "nope" }, { ok: false, status }));

    const error = await fetchHealth({
      baseUrl: "http://api.test",
      fetchImpl: fetchImpl as unknown as typeof fetch,
    }).catch((caught: unknown) => caught);

    expect(error).toBeInstanceOf(HealthCheckError);
    expect(error).toMatchObject({ kind: "http_error", status });
  });

  it("reports invalid JSON", async () => {
    const fetchImpl = fetchReturning(
      jsonResponse(null, { jsonError: new SyntaxError("Unexpected token") }),
    );

    await expect(
      fetchHealth({ baseUrl: "http://api.test", fetchImpl: fetchImpl as unknown as typeof fetch }),
    ).rejects.toMatchObject({ kind: "invalid_response" });
  });

  it.each([
    ["wrong shape", { status: "ok" }],
    ["unknown environment", { ...HEALTHY_PAYLOAD, environment: "staging" }],
    ["non-object", "ok"],
  ])("rejects an invalid health response structure (%s)", async (_label, payload) => {
    const fetchImpl = fetchReturning(jsonResponse(payload));

    await expect(
      fetchHealth({ baseUrl: "http://api.test", fetchImpl: fetchImpl as unknown as typeof fetch }),
    ).rejects.toMatchObject({ kind: "invalid_response" });
  });

  it("times out when the backend does not answer", async () => {
    vi.useFakeTimers();
    const promise = fetchHealth({
      baseUrl: "http://api.test",
      fetchImpl: hangingFetch() as unknown as typeof fetch,
      timeoutMs: 1000,
    });
    const assertion = expect(promise).rejects.toMatchObject({ kind: "timeout" });

    await vi.advanceTimersByTimeAsync(1000);
    await assertion;
  });

  it("is cancelled through an external AbortSignal", async () => {
    const controller = new AbortController();
    const promise = fetchHealth({
      baseUrl: "http://api.test",
      fetchImpl: hangingFetch() as unknown as typeof fetch,
      signal: controller.signal,
    });
    const assertion = expect(promise).rejects.toMatchObject({ kind: "aborted" });

    controller.abort();
    await assertion;
  });

  it("respects a signal that is already aborted", async () => {
    const controller = new AbortController();
    controller.abort();

    await expect(
      fetchHealth({
        baseUrl: "http://api.test",
        fetchImpl: hangingFetch() as unknown as typeof fetch,
        signal: controller.signal,
      }),
    ).rejects.toMatchObject({ kind: "aborted" });
  });

  it("rejects an invalid timeout value", async () => {
    await expect(
      fetchHealth({ baseUrl: "http://api.test", timeoutMs: 0 }),
    ).rejects.toMatchObject({ kind: "configuration" });
  });
});
