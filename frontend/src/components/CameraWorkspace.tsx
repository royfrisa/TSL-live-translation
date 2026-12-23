import { useRef, useState } from "react";

import { isCameraActive } from "../camera/cameraTypes";
import { useCamera } from "../camera/useCamera";
import { useLandmarks } from "../mediapipe/useLandmarks";
import type { CaptionUpdateMessage } from "../transport/messageTypes";
import { useLandmarkStream } from "../transport/useLandmarkStream";
import CameraControls from "./CameraControls";
import CameraPreview from "./CameraPreview";
import CameraStatus from "./CameraStatus";
import DebugPanel from "./DebugPanel";
import LandmarkOverlay from "./LandmarkOverlay";
import LandmarkStatus from "./LandmarkStatus";
import TransportStatus from "./TransportStatus";

/**
 * Camera workspace: owns the camera, landmark, and transport hooks and wires
 * the preview, status, controls, and debug view. Camera access is only
 * requested after an explicit user action; landmark models and streaming only
 * run while the camera is active.
 */
interface CameraWorkspaceProps {
  /** Forwards validated caption events to the app-level caption history. */
  onCaption?: (message: CaptionUpdateMessage) => void;
}

export default function CameraWorkspace({ onCaption }: CameraWorkspaceProps = {}) {
  const videoRef = useRef<HTMLVideoElement>(null);
  const camera = useCamera(videoRef);
  const [faceEnabled, setFaceEnabled] = useState(false);
  const [shareFaceData, setShareFaceData] = useState(false);
  const [debugEnabled, setDebugEnabled] = useState(false);

  const cameraActive = isCameraActive(camera.state);
  const landmarks = useLandmarks(videoRef, { enabled: cameraActive, faceEnabled });

  const landmarksReady =
    cameraActive &&
    (landmarks.modelStatuses.hand === "ready" ||
      landmarks.modelStatuses.pose === "ready" ||
      landmarks.modelStatuses.face === "ready");
  const stream = useLandmarkStream({
    enabled: landmarksReady,
    subscribe: landmarks.subscribe,
    shareFaceData,
    onCaption,
  });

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
              checked={shareFaceData}
              onChange={(event) => setShareFaceData(event.target.checked)}
            />
            Share face data with backend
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
        <p className="helper-text">
          Face data sharing is off by default: face landmarks stay on this device
          unless you enable it.
        </p>

        <LandmarkStatus
          enabled={cameraActive}
          modelStatuses={landmarks.modelStatuses}
          summary={landmarks.summary}
          stats={landmarks.stats}
        />
        <TransportStatus
          connectionState={stream.connectionState}
          stats={stream.stats}
          serverError={stream.serverError}
          onReconnect={stream.reconnect}
          onDisconnect={stream.disconnect}
        />
      </section>

      {debugEnabled && (
        <DebugPanel
          summary={landmarks.summary}
          stats={landmarks.stats}
          getLatestFrame={landmarks.getLatestFrame}
          transport={stream.stats}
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
