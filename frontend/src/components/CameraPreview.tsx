import type { ReactNode, RefObject } from "react";

import type { CameraState } from "../camera/cameraTypes";

interface CameraPreviewProps {
  videoRef: RefObject<HTMLVideoElement | null>;
  state: CameraState;
  /** Optional overlay (e.g. landmark canvas) rendered above the video. */
  overlay?: ReactNode;
}

function placeholderFor(state: CameraState): string {
  switch (state.status) {
    case "idle":
      return "Camera preview will appear here";
    case "requesting_permission":
    case "initializing":
    case "switching":
      return "Starting camera…";
    case "active":
      return "";
    case "error":
      return "Camera preview is unavailable";
  }
}

/**
 * Live preview. The <video> element is always mounted so the camera hook can
 * attach a stream at any time; the stream itself is assigned through the ref
 * (never through React props), so playback does not cause re-renders.
 */
export default function CameraPreview({ videoRef, state, overlay }: CameraPreviewProps) {
  const placeholder = placeholderFor(state);

  return (
    <div className="video-frame">
      <video
        ref={videoRef}
        autoPlay
        muted
        playsInline
        aria-label="Camera preview"
      />
      {overlay}
      {placeholder && <div className="video-placeholder">{placeholder}</div>}
    </div>
  );
}
