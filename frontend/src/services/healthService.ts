/**
 * Backend health API client.
 *
 * Responsibilities: resolve the API base URL, join the /api/health path, apply
 * a timeout with AbortController, and validate the response before it is
 * treated as healthy. UI state lives in hooks/useBackendHealth.ts.
 */

import type { AppEnvironment, HealthCheckErrorKind, HealthResponse } from "../types/api";

export const DEFAULT_API_BASE_URL = "http://127.0.0.1:8000";
export const DEFAULT_TIMEOUT_MS = 5000;
export const HEALTH_PATH = "/api/health";

const APP_ENVIRONMENTS: readonly AppEnvironment[] = ["development", "test", "production"];

/** Typed, user-safe failure raised by the health service. */
export class HealthCheckError extends Error {
  readonly kind: HealthCheckErrorKind;
  readonly status?: number;

  constructor(
    kind: HealthCheckErrorKind,
    message: string,
    options: { status?: number; cause?: unknown } = {},
  ) {
    super(message, { cause: options.cause });
    this.name = "HealthCheckError";
    this.kind = kind;
    this.status = options.status;
  }
}

/**
 * Base URL for backend requests. VITE_* values are public (they end up in the
 * shipped bundle), so never put secrets there.
 */
export function getApiBaseUrl(): string {
  const configured: unknown = import.meta.env.VITE_API_BASE_URL;
  if (typeof configured === "string" && configured.trim().length > 0) {
    return configured.trim();
  }
  return DEFAULT_API_BASE_URL;
}

/**
 * Join the health path onto the configured base URL.
 *
 * - Trailing slashes are ignored: `http://host:8000/` -> `http://host:8000/api/health`.
 * - A base path prefix is preserved: `http://host/prefix` -> `http://host/prefix/api/health`.
 * - Query strings and fragments on the base are discarded.
 */
export function buildHealthUrl(baseUrl: string = getApiBaseUrl()): string {
  let url: URL;
  try {
    url = new URL(baseUrl);
  } catch (cause) {
    throw new HealthCheckError(
      "configuration",
      "VITE_API_BASE_URL must be an absolute http(s) URL.",
      { cause },
    );
  }

  if (url.protocol !== "http:" && url.protocol !== "https:") {
    throw new HealthCheckError(
      "configuration",
      "VITE_API_BASE_URL must use http or https.",
    );
  }

  url.pathname = `${url.pathname.replace(/\/+$/, "")}${HEALTH_PATH}`;
  url.search = "";
  url.hash = "";
  return url.toString();
}

/** Structural validation: only a well-formed health payload counts as healthy. */
export function isHealthResponse(value: unknown): value is HealthResponse {
  if (typeof value !== "object" || value === null) return false;
  const candidate = value as Record<string, unknown>;
  return (
    candidate.status === "ok" &&
    typeof candidate.service === "string" &&
    candidate.service.length > 0 &&
    typeof candidate.version === "string" &&
    candidate.version.length > 0 &&
    typeof candidate.environment === "string" &&
    APP_ENVIRONMENTS.includes(candidate.environment as AppEnvironment) &&
    typeof candidate.model === "string" &&
    candidate.model.length > 0
  );
}

export interface FetchHealthOptions {
  baseUrl?: string;
  timeoutMs?: number;
  /** Caller-owned signal (e.g. component unmount); abort propagates to fetch. */
  signal?: AbortSignal;
  /** Injectable for tests. Defaults to the global fetch. */
  fetchImpl?: typeof fetch;
}

export async function fetchHealth(options: FetchHealthOptions = {}): Promise<HealthResponse> {
  const {
    baseUrl = getApiBaseUrl(),
    timeoutMs = DEFAULT_TIMEOUT_MS,
    signal: externalSignal,
    fetchImpl = fetch,
  } = options;

  if (!Number.isFinite(timeoutMs) || timeoutMs <= 0) {
    throw new HealthCheckError("configuration", "timeoutMs must be a positive number.");
  }

  const url = buildHealthUrl(baseUrl);
  const controller = new AbortController();
  let timedOut = false;
  let timer: ReturnType<typeof setTimeout> | undefined;

  const onExternalAbort = () => controller.abort();
  if (externalSignal?.aborted) {
    controller.abort();
  } else {
    externalSignal?.addEventListener("abort", onExternalAbort, { once: true });
    timer = setTimeout(() => {
      timedOut = true;
      controller.abort();
    }, timeoutMs);
  }

  try {
    const response = await fetchImpl(url, {
      method: "GET",
      headers: { Accept: "application/json" },
      signal: controller.signal,
    });

    if (!response.ok) {
      throw new HealthCheckError(
        "http_error",
        `The backend responded with HTTP ${response.status}.`,
        { status: response.status },
      );
    }

    let payload: unknown;
    try {
      payload = await response.json();
    } catch (cause) {
      throw new HealthCheckError(
        "invalid_response",
        "The backend returned a response that is not valid JSON.",
        { cause },
      );
    }

    if (!isHealthResponse(payload)) {
      throw new HealthCheckError(
        "invalid_response",
        "The backend returned an unexpected health response.",
      );
    }
    return payload;
  } catch (error) {
    if (error instanceof HealthCheckError) throw error;
    if (timedOut) {
      throw new HealthCheckError(
        "timeout",
        `The backend did not respond within ${timeoutMs} ms.`,
        { cause: error },
      );
    }
    if (
      controller.signal.aborted ||
      (error instanceof Error && error.name === "AbortError")
    ) {
      throw new HealthCheckError("aborted", "The health request was cancelled.", {
        cause: error,
      });
    }
    throw new HealthCheckError("network", "Could not reach the backend.", {
      cause: error,
    });
  } finally {
    if (timer !== undefined) clearTimeout(timer);
    externalSignal?.removeEventListener("abort", onExternalAbort);
  }
}
