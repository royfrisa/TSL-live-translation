import type { BackendConnection, ModelStatus } from "../types/api";

const CONNECTION_LABELS: Record<BackendConnection, string> = {
  connecting: "Connecting…",
  connected: "Connected",
  unavailable: "Unavailable",
};

const MODEL_LABELS: Record<ModelStatus, string> = {
  not_configured: "Not configured",
  ready: "Ready",
  unknown: "Unknown",
};

interface ConnectionStatusProps {
  connection: BackendConnection;
  modelStatus: ModelStatus;
}

/**
 * Two independent indicators: backend connectivity and recognition-model
 * readiness. A connected backend with no model is still "Connected".
 */
export default function ConnectionStatus({
  connection,
  modelStatus,
}: ConnectionStatusProps) {
  return (
    <div className="connection-status" aria-live="polite">
      <span className={`status-pill connection-${connection}`}>
        <span className="status-dot" aria-hidden="true" />
        Backend: {CONNECTION_LABELS[connection]}
      </span>
      <span className={`status-pill model-${modelStatus}`}>
        <span className="status-dot" aria-hidden="true" />
        Recognition model: {MODEL_LABELS[modelStatus]}
      </span>
    </div>
  );
}
