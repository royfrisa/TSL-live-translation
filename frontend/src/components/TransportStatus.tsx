import type { ConnectionState, StreamStats } from "../transport/streamTypes";

interface TransportStatusProps {
  connectionState: ConnectionState;
  stats: StreamStats;
  serverError: string | null;
  onReconnect: () => void;
  onDisconnect: () => void;
}

const CONNECTION_LABELS: Record<ConnectionState, string> = {
  disconnected: "Disconnected",
  connecting: "Connecting…",
  connected: "Connected",
  reconnecting: "Reconnecting…",
  error: "Error",
};

/**
 * Landmark transport status: WebSocket connection plus bounded-stream counters.
 * Deliberately separate from backend health and model readiness.
 */
export default function TransportStatus({
  connectionState,
  stats,
  serverError,
  onReconnect,
  onDisconnect,
}: TransportStatusProps) {
  const canDisconnect =
    connectionState === "connected" ||
    connectionState === "connecting" ||
    connectionState === "reconnecting";
  const canReconnect =
    connectionState === "disconnected" || connectionState === "error";

  return (
    <div className="transport-status">
      <div className="transport-badges">
        <span className={`status-pill transport-${connectionState}`}>
          <span className="status-dot" aria-hidden="true" />
          Landmark stream: {CONNECTION_LABELS[connectionState]}
        </span>
        <span className="transport-counters">
          Sent {stats.framesSent} · Acknowledged {stats.framesAcknowledged} · Dropped{" "}
          {stats.framesDropped} · Predictions {stats.predictionsReceived}
        </span>
      </div>

      {serverError && (
        <p className="transport-error-message" role="alert">
          {serverError}
        </p>
      )}

      {(canReconnect || canDisconnect) && (
        <div className="camera-actions">
          {canReconnect && (
            <button type="button" className="secondary" onClick={onReconnect}>
              Reconnect stream
            </button>
          )}
          {canDisconnect && (
            <button type="button" className="secondary" onClick={onDisconnect}>
              Disconnect stream
            </button>
          )}
        </div>
      )}
    </div>
  );
}
