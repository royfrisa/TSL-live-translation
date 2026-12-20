import { describeCameraError } from "../camera/cameraErrors";
import type { CameraState } from "../camera/cameraTypes";

interface CameraStatusProps {
  state: CameraState;
}

const STATUS_LABELS: Record<Exclude<CameraState["status"], "error">, string> = {
  idle: "Camera off",
  requesting_permission: "Requesting permission…",
  initializing: "Starting camera…",
  switching: "Switching camera…",
  active: "Camera on",
};

function messageFor(state: CameraState): string {
  switch (state.status) {
    case "idle":
      return "Camera is off. Start the camera to begin.";
    case "requesting_permission":
      return "Waiting for camera permission…";
    case "initializing":
      return "Preparing the camera preview…";
    case "switching":
      return "Switching camera…";
    case "active":
      return "Camera is running locally in this browser. Video stays on this device.";
    case "error":
      return describeCameraError(state.error).message;
  }
}

export default function CameraStatus({ state }: CameraStatusProps) {
  const label =
    state.status === "error"
      ? describeCameraError(state.error).title
      : STATUS_LABELS[state.status];

  return (
    <div className="camera-status">
      <span className={`status status-${state.status}`}>{label}</span>
      <p className="helper-text" role="status" aria-live="polite">
        {messageFor(state)}
      </p>
    </div>
  );
}
