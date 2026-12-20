import { useRef } from "react";

import { useCamera } from "../camera/useCamera";
import CameraControls from "./CameraControls";
import CameraPreview from "./CameraPreview";
import CameraStatus from "./CameraStatus";

/**
 * Camera workspace: owns the camera hook and wires the preview, status, and
 * controls. Camera access is only requested after an explicit user action.
 */
export default function CameraWorkspace() {
  const videoRef = useRef<HTMLVideoElement>(null);
  const camera = useCamera(videoRef);

  return (
    <section className="workspace-column" aria-labelledby="camera-workspace-heading">
      <div className="section-heading">
        <p className="eyebrow">INPUT</p>
        <h2 id="camera-workspace-heading" className="section-title">
          Camera workspace
        </h2>
        <p className="section-hint">
          Position yourself so your hands and upper body are visible in the frame.
        </p>
      </div>

      <section className="panel camera-panel" aria-label="Camera">
        <CameraPreview videoRef={videoRef} state={camera.state} />
        <CameraStatus state={camera.state} />
        <CameraControls
          state={camera.state}
          devices={camera.devices}
          selectedDeviceId={camera.selectedDeviceId}
          onStart={() => void camera.start()}
          onStop={camera.stop}
          onRetry={() => void camera.retry()}
          onSwitch={() => void camera.switchCamera()}
          onSelectDevice={(deviceId) => void camera.selectDevice(deviceId)}
        />
      </section>

      <ul className="framing-tips">
        <li>Keep your hands inside the frame and avoid covering them.</li>
        <li>Use even lighting and face the camera directly.</li>
        <li>Stay about one to two metres from the camera.</li>
      </ul>
    </section>
  );
}
