/**
 * Camera domain types.
 *
 * `CameraState` is a discriminated union: exactly one status applies at a time,
 * so the UI can never show contradictions such as "active" and "stopped".
 * Camera state is intentionally independent from backend connectivity
 * (hooks/useBackendHealth) and recognition-model state.
 */

export type CameraErrorKind =
  | "unsupported"
  | "permission_denied"
  | "no_camera"
  | "camera_in_use"
  | "constraints"
  | "interrupted"
  | "security"
  | "playback"
  | "device_lost"
  | "unknown";

export type CameraState =
  | { status: "idle" }
  | { status: "requesting_permission" }
  | { status: "initializing" }
  | { status: "switching"; deviceId: string | null }
  | { status: "active"; deviceId: string | null }
  | { status: "error"; error: CameraErrorKind };

export type CameraStatus = CameraState["status"];

export interface CameraDevice {
  deviceId: string;
  label: string;
}

/** A request is in flight; controls should avoid starting another one. */
export function isCameraBusy(state: CameraState): boolean {
  return (
    state.status === "requesting_permission" ||
    state.status === "initializing" ||
    state.status === "switching"
  );
}

export function isCameraActive(state: CameraState): boolean {
  return state.status === "active";
}
