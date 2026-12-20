/**
 * Camera lifecycle hook.
 *
 * Owns the single active MediaStream, the camera state machine, and the device
 * list. Every operation takes a monotonically increasing "operation id"; a
 * request that resolves after a newer operation (or after stop/unmount) is
 * discarded and its stream is stopped immediately. This prevents an older
 * getUserMedia promise from overwriting a newer camera selection.
 *
 * Tracks are stopped in every exit path: stop(), switch, error, stale
 * resolution, unexpected track end, and unmount.
 */

import { useCallback, useEffect, useRef, useState } from "react";
import type { RefObject } from "react";

import { cameraErrorFromUnknown } from "./cameraErrors";
import {
  attachStreamToVideo,
  buildVideoConstraints,
  detachStreamFromVideo,
  isCameraSupported,
  listVideoInputDevices,
  requestCameraStream,
  stopStream,
} from "./cameraService";
import type { CameraDevice, CameraState } from "./cameraTypes";

export interface UseCameraResult {
  state: CameraState;
  devices: CameraDevice[];
  selectedDeviceId: string | null;
  start: () => Promise<void>;
  stop: () => void;
  retry: () => Promise<void>;
  switchCamera: () => Promise<void>;
  selectDevice: (deviceId: string) => Promise<void>;
}

export function useCamera(videoRef: RefObject<HTMLVideoElement | null>): UseCameraResult {
  const [state, setState] = useState<CameraState>({ status: "idle" });
  const [devices, setDevices] = useState<CameraDevice[]>([]);
  const [selectedDeviceId, setSelectedDeviceId] = useState<string | null>(null);

  const streamRef = useRef<MediaStream | null>(null);
  const operationRef = useRef(0);
  const mountedRef = useRef(true);
  const trackEndCleanupRef = useRef<(() => void) | null>(null);

  /** Release the active stream and clear the preview. Idempotent. */
  const releaseCurrentStream = useCallback(() => {
    trackEndCleanupRef.current?.();
    trackEndCleanupRef.current = null;
    stopStream(streamRef.current);
    streamRef.current = null;
    detachStreamFromVideo(videoRef.current);
  }, [videoRef]);

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
      operationRef.current += 1;
      releaseCurrentStream();
    };
  }, [releaseCurrentStream]);

  const openCamera = useCallback(
    async (deviceId: string | null, mode: "start" | "switch") => {
      if (!isCameraSupported()) {
        setState({ status: "error", error: "unsupported" });
        return;
      }
      const video = videoRef.current;
      if (!video) {
        setState({ status: "error", error: "playback" });
        return;
      }

      const operation = ++operationRef.current;
      releaseCurrentStream();
      setState(
        mode === "switch"
          ? { status: "switching", deviceId }
          : { status: "requesting_permission" },
      );

      let stream: MediaStream | null = null;
      try {
        stream = await requestCameraStream(buildVideoConstraints({ deviceId }));

        if (!mountedRef.current || operation !== operationRef.current) {
          stopStream(stream);
          return;
        }

        // Register before attaching so stop()/unmount can always release the
        // tracks, even while metadata or playback is still pending.
        streamRef.current = stream;
        setState({ status: "initializing" });
        await attachStreamToVideo(video, stream);

        if (!mountedRef.current || operation !== operationRef.current) {
          stopStream(stream);
          if (streamRef.current === stream) streamRef.current = null;
          if (video.srcObject === stream) detachStreamFromVideo(video);
          return;
        }

        const track = stream.getVideoTracks()[0];
        const handleTrackEnded = () => {
          // Fires on device disconnection or external termination, not on our stop().
          if (streamRef.current !== stream) return;
          operationRef.current += 1;
          releaseCurrentStream();
          setState({ status: "error", error: "device_lost" });
        };
        track?.addEventListener("ended", handleTrackEnded);
        trackEndCleanupRef.current = () => track?.removeEventListener("ended", handleTrackEnded);

        const activeDeviceId = deviceId ?? track?.getSettings().deviceId ?? null;
        setSelectedDeviceId(activeDeviceId);
        setState({ status: "active", deviceId: activeDeviceId });

        // Labels/device list are only reliable after permission is granted.
        const availableDevices = await listVideoInputDevices().catch(() => [] as CameraDevice[]);
        if (mountedRef.current && operation === operationRef.current) {
          setDevices(availableDevices);
        }
      } catch (error) {
        stopStream(stream);
        if (streamRef.current === stream) streamRef.current = null;
        if (video.srcObject === stream) detachStreamFromVideo(video);
        if (!mountedRef.current || operation !== operationRef.current) return;
        setState({ status: "error", error: cameraErrorFromUnknown(error).kind });
      }
    },
    [releaseCurrentStream, videoRef],
  );

  const start = useCallback(() => openCamera(selectedDeviceId, "start"), [openCamera, selectedDeviceId]);

  const stop = useCallback(() => {
    operationRef.current += 1;
    releaseCurrentStream();
    setState({ status: "idle" });
  }, [releaseCurrentStream]);

  const retry = useCallback(() => {
    // Overconstrained requests fall back to default constraints.
    const deviceId = state.status === "error" && state.error === "constraints" ? null : selectedDeviceId;
    return openCamera(deviceId, "start");
  }, [openCamera, selectedDeviceId, state]);

  const selectDevice = useCallback(
    async (deviceId: string) => {
      if (state.status === "active" && state.deviceId === deviceId) return;
      await openCamera(deviceId, "switch");
    },
    [openCamera, state],
  );

  const switchCamera = useCallback(async () => {
    if (devices.length < 2) return;
    const currentIndex = devices.findIndex((device) => device.deviceId === selectedDeviceId);
    const next = devices[(currentIndex + 1) % devices.length];
    await openCamera(next.deviceId, "switch");
  }, [devices, openCamera, selectedDeviceId]);

  // Keep the device list current when cameras are plugged in or removed.
  useEffect(() => {
    const mediaDevices = navigator.mediaDevices;
    if (typeof mediaDevices?.addEventListener !== "function") return;
    const handleDeviceChange = () => {
      void listVideoInputDevices()
        .then((available) => {
          if (mountedRef.current) setDevices(available);
        })
        .catch(() => {});
    };
    mediaDevices.addEventListener("devicechange", handleDeviceChange);
    return () => mediaDevices.removeEventListener("devicechange", handleDeviceChange);
  }, []);

  return {
    state,
    devices,
    selectedDeviceId,
    start,
    stop,
    retry,
    switchCamera,
    selectDevice,
  };
}
