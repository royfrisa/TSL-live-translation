import { useRef, useState } from "react";

import { isCameraActive } from "../camera/cameraTypes";
import { useCamera } from "../camera/useCamera";
import { useLandmarks } from "../mediapipe/useLandmarks";
import CameraControls from "./CameraControls";
import CameraPreview from "./CameraPreview";
import CameraStatus from "./CameraStatus";
import DebugPanel from "./DebugPanel";
import LandmarkOverlay from "./LandmarkOverlay";
import LandmarkStatus from "./LandmarkStatus";

/**
 * Camera workspace: owns the camera and landmark hooks and wires preview,
 * status, controls, and the debug view. Camera access is only requested after
 * an explicit user action, and landmark models only run while the camera is
 * active.
 */
export default function CameraWorkspace() {
  const videoRef = useRef<HTMLVideoElement>(null);
  const camera = useCamera(videoRef);
  const [faceEnabled, setFaceEnabled] = useState(false);
  const [debugEnabled, setDebugEnabled] = useState(false);

  const cameraActive = isCameraActive(camera.state);
  const landmarks = useLandmarks(videoRef, { enabled: cameraActive, faceEnabled });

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
        <CameraPreview
          videoRef={videoRef}
          state={camera.state}
          overlay={
            <LandmarkOverlay subscribe={landmarks.subscribe} showFace={faceEnabled} />
          }
        />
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

        <div className="camera-options">
          <label className="toggle">
            <input
              type="checkbox"
              checked={faceEnabled}
              onChange={(event) => setFaceEnabled(event.target.checked)}
            />
            Face landmarks
          </label>
          <label className="toggle">
            <input
              type="checkbox"
              checked={debugEnabled}
              onChange={(event) => setDebugEnabled(event.target.checked)}
            />
            Developer debug
          </label>
        </div>

        <LandmarkStatus
          enabled={cameraActive}
          modelStatuses={landmarks.modelStatuses}
          summary={landmarks.summary}
          stats={landmarks.stats}
        />
      </section>

      {debugEnabled && (
        <DebugPanel
          summary={landmarks.summary}
          stats={landmarks.stats}
          getLatestFrame={landmarks.getLatestFrame}
        />
      )}

      <ul className="framing-tips">
        <li>Keep your hands inside the frame and avoid covering them.</li>
        <li>Use even lighting and face the camera directly.</li>
        <li>Stay about one to two metres from the camera.</li>
      </ul>
    </section>
  );
}
