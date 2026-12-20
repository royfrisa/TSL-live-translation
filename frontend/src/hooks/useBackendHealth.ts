/**
 * React hook that tracks backend connectivity and model readiness.
 *
 * - Runs one health check on mount and aborts it on unmount.
 * - `retry()` cancels any in-flight request and starts a fresh one, so rapid
 *   retries never stack up duplicate requests.
 * - Connection state (backend reachable?) is independent from model state
 *   (recognition model configured?), because a healthy backend may legitimately
 *   report `model: "not_configured"`.
 */

import { useCallback, useEffect, useRef, useState } from "react";

import { fetchHealth, HealthCheckError } from "../services/healthService";
import type {
  BackendConnection,
  HealthCheckErrorKind,
  HealthResponse,
  ModelStatus,
} from "../types/api";

export interface BackendHealthState {
  connection: BackendConnection;
  health: HealthResponse | null;
  errorKind: HealthCheckErrorKind | null;
  modelStatus: ModelStatus;
}

export interface UseBackendHealthResult extends BackendHealthState {
  isChecking: boolean;
  retry: () => void;
}

const INITIAL_STATE: BackendHealthState = {
  connection: "connecting",
  health: null,
  errorKind: null,
  modelStatus: "unknown",
};

function toModelStatus(health: HealthResponse): ModelStatus {
  return health.model === "not_configured" ? "not_configured" : "ready";
}

export function useBackendHealth(): UseBackendHealthResult {
  const [state, setState] = useState<BackendHealthState>(INITIAL_STATE);
  const requestRef = useRef<AbortController | null>(null);

  /** Start a request without synchronously updating state (safe in effects). */
  const startRequest = useCallback(() => {
    requestRef.current?.abort();
    const controller = new AbortController();
    requestRef.current = controller;

    fetchHealth({ signal: controller.signal })
      .then((health) => {
        if (controller.signal.aborted) return;
        setState({
          connection: "connected",
          health,
          errorKind: null,
          modelStatus: toModelStatus(health),
        });
      })
      .catch((error: unknown) => {
        if (controller.signal.aborted) return;
        setState({
          connection: "unavailable",
          health: null,
          errorKind: error instanceof HealthCheckError ? error.kind : "network",
          modelStatus: "unknown",
        });
      });
  }, []);

  const retry = useCallback(() => {
    setState((previous) => ({
      ...previous,
      connection: "connecting",
      errorKind: null,
    }));
    startRequest();
  }, [startRequest]);

  useEffect(() => {
    startRequest();
    return () => {
      requestRef.current?.abort();
    };
  }, [startRequest]);

  return {
    ...state,
    isChecking: state.connection === "connecting",
    retry,
  };
}
