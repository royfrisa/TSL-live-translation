/**
 * Types shared by the frontend API layer.
 *
 * HealthResponse mirrors backend/app/schemas/health.py. Keep both sides in sync
 * when the contract changes (see docs/SETUP.md).
 */

export type AppEnvironment = "development" | "test" | "production";

export interface HealthResponse {
  status: "ok";
  service: string;
  version: string;
  environment: AppEnvironment;
  /** "not_configured" until a validated recognition model is loaded. */
  model: string;
}

/** Backend connectivity only. Model readiness is tracked separately. */
export type BackendConnection = "connecting" | "connected" | "unavailable";

/** Whether a trained recognition model is actually serving predictions. */
export type ModelStatus = "not_configured" | "ready" | "unknown";

export type HealthCheckErrorKind =
  | "network"
  | "timeout"
  | "aborted"
  | "http_error"
  | "invalid_response"
  | "configuration";
