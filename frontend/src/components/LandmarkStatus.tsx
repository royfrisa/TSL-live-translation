import type {
  LandmarkModel,
  LandmarkStats,
  LandmarkSummary,
  ModelStatus,
} from "../mediapipe/types";

interface LandmarkStatusProps {
  enabled: boolean;
  modelStatuses: Record<LandmarkModel, ModelStatus>;
  summary: LandmarkSummary | null;
  stats: LandmarkStats;
}

const MODEL_STATUS_LABELS: Record<ModelStatus, string> = {
  disabled: "Off",
  loading: "Loading…",
  ready: "Ready",
  error: "Failed",
};

const MODEL_LABELS: Record<LandmarkModel, string> = {
  hand: "Hand",
  pose: "Pose",
  face: "Face",
};

function detectionLabel(value: boolean): string {
  return value ? "Detected" : "Not detected";
}

export default function LandmarkStatus({
  enabled,
  modelStatuses,
  summary,
  stats,
}: LandmarkStatusProps) {
  return (
    <div className="landmark-status">
      <div className="landmark-models" aria-label="Landmark model status">
        {(["hand", "pose", "face"] as const).map((model) => (
          <span key={model} className={`status-pill model-status-${modelStatuses[model]}`}>
            <span className="status-dot" aria-hidden="true" />
            {MODEL_LABELS[model]}: {MODEL_STATUS_LABELS[modelStatuses[model]]}
          </span>
        ))}
      </div>

      <p className="helper-text" role="status" aria-live="polite">
        {!enabled
          ? "Landmark extraction starts when the camera is running."
          : summary
            ? `Hands: ${summary.handCount} · Pose: ${detectionLabel(summary.poseDetected)} · Face: ${detectionLabel(summary.faceDetected)}`
            : "Waiting for the first processed frame…"}
      </p>

      {enabled && stats.processedFrames > 0 && (
        <p className="helper-text">
          {stats.fps} fps ·{" "}
          {stats.averageLatencyMs === null ? "latency n/a" : `${Math.round(stats.averageLatencyMs)} ms avg latency`}{" "}
          · {stats.processedFrames} frames processed
        </p>
      )}
    </div>
  );
}
