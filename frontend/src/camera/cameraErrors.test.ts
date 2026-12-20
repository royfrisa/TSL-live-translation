import { describe, expect, it } from "vitest";

import { CameraError, cameraErrorFromUnknown, describeCameraError } from "./cameraErrors";
import type { CameraErrorKind } from "./cameraTypes";

describe("cameraErrorFromUnknown", () => {
  it.each([
    ["NotAllowedError", "permission_denied"],
    ["PermissionDeniedError", "permission_denied"],
    ["NotFoundError", "no_camera"],
    ["DevicesNotFoundError", "no_camera"],
    ["NotReadableError", "camera_in_use"],
    ["TrackStartError", "camera_in_use"],
    ["OverconstrainedError", "constraints"],
    ["ConstraintNotSatisfiedError", "constraints"],
    ["AbortError", "interrupted"],
    ["SecurityError", "security"],
    ["TypeError", "unsupported"],
  ])("maps %s to %s", (name, kind) => {
    const error = cameraErrorFromUnknown(new DOMException("raw browser text", name));

    expect(error).toBeInstanceOf(CameraError);
    expect(error.kind).toBe(kind);
  });

  it("passes an existing CameraError through unchanged", () => {
    const original = new CameraError("playback", "preview failed");

    expect(cameraErrorFromUnknown(original)).toBe(original);
  });

  it("maps unrecognized values to unknown", () => {
    expect(cameraErrorFromUnknown(new Error("boom")).kind).toBe("unknown");
    expect(cameraErrorFromUnknown("not an error").kind).toBe("unknown");
  });
});

describe("describeCameraError", () => {
  const kinds: CameraErrorKind[] = [
    "unsupported",
    "permission_denied",
    "no_camera",
    "camera_in_use",
    "constraints",
    "interrupted",
    "security",
    "playback",
    "device_lost",
    "unknown",
  ];

  it.each(kinds)("provides user-facing copy for %s", (kind) => {
    const copy = describeCameraError(kind);

    expect(copy.title.length).toBeGreaterThan(0);
    expect(copy.message.length).toBeGreaterThan(0);
  });

  it("only marks unsupported browsers as non-retryable", () => {
    expect(describeCameraError("unsupported").canRetry).toBe(false);
    for (const kind of kinds.filter((value) => value !== "unsupported")) {
      expect(describeCameraError(kind).canRetry).toBe(true);
    }
  });

  it("distinguishes permission denial from other failures", () => {
    expect(describeCameraError("permission_denied").title).toMatch(/permission/i);
    expect(describeCameraError("no_camera").title).not.toMatch(/permission/i);
    expect(describeCameraError("camera_in_use").title).not.toMatch(/permission/i);
  });
});
