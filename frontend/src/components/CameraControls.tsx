import { describeCameraError } from "../camera/cameraErrors";
import {
  isCameraActive,
  isCameraBusy,
  type CameraDevice,
  type CameraState,
} from "../camera/cameraTypes";

interface CameraControlsProps {
  state: CameraState;
  devices: CameraDevice[];
  selectedDeviceId: string | null;
  onStart: () => void;
  onStop: () => void;
  onRetry: () => void;
  onSwitch: () => void;
  onSelectDevice: (deviceId: string) => void;
}

export default function CameraControls({
  state,
  devices,
  selectedDeviceId,
  onStart,
  onStop,
  onRetry,
  onSwitch,
  onSelectDevice,
}: CameraControlsProps) {
  const busy = isCameraBusy(state);
  const active = isCameraActive(state);
  const failed = state.status === "error";
  const canRetry = failed && describeCameraError(state.error).canRetry;
  const canChooseDevice = active && devices.length > 1;

  return (
    <div className="camera-controls">
      <div className="camera-actions">
        {failed ? (
          canRetry && (
            <button type="button" onClick={onRetry}>
              Retry camera
            </button>
          )
        ) : (
          <button type="button" onClick={onStart} disabled={busy || active}>
            Start camera
          </button>
        )}
        <button
          type="button"
          className="secondary"
          onClick={onStop}
          disabled={!busy && !active}
        >
          Stop camera
        </button>
        {canChooseDevice && (
          <button type="button" className="secondary" onClick={onSwitch}>
            Switch camera
          </button>
        )}
      </div>

      {canChooseDevice && (
        <label className="camera-select">
          <span>Camera device</span>
          <select
            value={selectedDeviceId ?? ""}
            onChange={(event) => onSelectDevice(event.target.value)}
          >
            {devices.map((device) => (
              <option key={device.deviceId} value={device.deviceId}>
                {device.label}
              </option>
            ))}
          </select>
        </label>
      )}
    </div>
  );
}
