/**
 * Camera error mapping and user-facing copy.
 *
 * Browser exceptions are mapped to a small set of kinds. Only the copy from
 * `describeCameraError` is shown to users; raw exception messages and stack
 * traces are never rendered.
 */

import type { CameraErrorKind } from "./cameraTypes";

export class CameraError extends Error {
  readonly kind: CameraErrorKind;

  constructor(kind: CameraErrorKind, message: string, options: { cause?: unknown } = {}) {
    super(message, { cause: options.cause });
    this.name = "CameraError";
    this.kind = kind;
  }
}

/** Map a DOMException / unknown thrown value to a typed camera error. */
export function cameraErrorFromUnknown(error: unknown): CameraError {
  if (error instanceof CameraError) return error;

  const name =
    typeof error === "object" && error !== null && "name" in error
      ? String((error as { name: unknown }).name)
      : "";

  switch (name) {
    case "NotAllowedError":
    case "PermissionDeniedError":
      return new CameraError("permission_denied", "Camera permission was denied.", { cause: error });
    case "NotFoundError":
    case "DevicesNotFoundError":
      return new CameraError("no_camera", "No camera device is available.", { cause: error });
    case "NotReadableError":
    case "TrackStartError":
      return new CameraError("camera_in_use", "The camera could not be read.", { cause: error });
    case "OverconstrainedError":
    case "ConstraintNotSatisfiedError":
      return new CameraError("constraints", "The requested camera settings are unsupported.", {
        cause: error,
      });
    case "AbortError":
      return new CameraError("interrupted", "The camera request was interrupted.", { cause: error });
    case "SecurityError":
      return new CameraError("security", "Camera access is blocked by security settings.", {
        cause: error,
      });
    case "TypeError":
      // getUserMedia throws TypeError when the API/constraints are unusable.
      return new CameraError("unsupported", "Camera access is not supported here.", {
        cause: error,
      });
    default:
      return new CameraError("unknown", "An unexpected camera error occurred.", { cause: error });
  }
}

export interface CameraErrorCopy {
  title: string;
  message: string;
  canRetry: boolean;
}

const CAMERA_ERROR_COPY: Record<CameraErrorKind, CameraErrorCopy> = {
  unsupported: {
    title: "Camera not supported",
    message:
      "This browser does not support camera access. Use a recent version of Chrome, Safari, Edge or Firefox over HTTPS or localhost.",
    canRetry: false,
  },
  permission_denied: {
    title: "Camera permission denied",
    message:
      "Camera access was blocked. Allow the camera for this site in your browser settings, then try again.",
    canRetry: true,
  },
  no_camera: {
    title: "No camera found",
    message:
      "No camera is available. Connect a camera or use a device with a built-in camera, then try again.",
    canRetry: true,
  },
  camera_in_use: {
    title: "Camera unavailable",
    message:
      "The camera could not be started. Another application or tab may be using it. Close it and try again.",
    canRetry: true,
  },
  constraints: {
    title: "Camera settings not supported",
    message:
      "This camera does not support the requested settings. Retry to use the default settings.",
    canRetry: true,
  },
  interrupted: {
    title: "Camera request interrupted",
    message: "The camera request was interrupted. Please try again.",
    canRetry: true,
  },
  security: {
    title: "Camera blocked",
    message:
      "Camera access is blocked by browser security settings. Open the app over HTTPS or localhost and check site permissions.",
    canRetry: true,
  },
  playback: {
    title: "Preview failed",
    message:
      "The camera stream started but the preview could not be displayed. Stop and start the camera again.",
    canRetry: true,
  },
  device_lost: {
    title: "Camera disconnected",
    message: "The camera was disconnected. Reconnect it and try again.",
    canRetry: true,
  },
  unknown: {
    title: "Camera error",
    message: "Something went wrong while starting the camera. Please try again.",
    canRetry: true,
  },
};

export function describeCameraError(kind: CameraErrorKind): CameraErrorCopy {
  return CAMERA_ERROR_COPY[kind];
}
