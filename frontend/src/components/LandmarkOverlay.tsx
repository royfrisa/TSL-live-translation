import { useEffect, useRef } from "react";

import { drawLandmarkOverlay } from "../mediapipe/overlayDrawing";
import type { LandmarkFrame } from "../mediapipe/types";

interface LandmarkOverlayProps {
  subscribe: (listener: (frame: LandmarkFrame) => void) => () => void;
  showFace: boolean;
}

/**
 * Canvas overlay above the camera preview. Draws imperatively per frame so
 * landmark updates never trigger React re-renders.
 */
export default function LandmarkOverlay({ subscribe, showFace }: LandmarkOverlayProps) {
  const canvasRef = useRef<HTMLCanvasElement>(null);

  useEffect(
    () =>
      subscribe((frame) => {
        if (canvasRef.current) {
          drawLandmarkOverlay(canvasRef.current, frame, { showFace });
        }
      }),
    [subscribe, showFace],
  );

  return <canvas ref={canvasRef} className="landmark-overlay" aria-hidden="true" />;
}
