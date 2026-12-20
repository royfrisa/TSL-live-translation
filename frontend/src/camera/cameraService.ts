/**
 * Browser camera primitives.
 *
 * Thin, side-effect-free wrappers around the MediaDevices API so the camera
 * lifecycle (useCamera) stays separate from browser details and everything is
 * individually testable. No video is recorded, stored, or transmitted.
 */

import { CameraError } from "./cameraErrors";
import type { CameraDevice } from "./cameraTypes";

/** Minimum `HTMLMediaElement.readyState` meaning metadata is available. */
export const VIDEO_HAVE_METADATA = 1;

export function isCameraSupported(
  mediaDevices: Pick<MediaDevices, "getUserMedia"> | undefined = navigator.mediaDevices,
): boolean {
  return typeof mediaDevices?.getUserMedia === "function";
}

export interface VideoConstraintOptions {
  deviceId?: string | null;
  facingMode?: "user" | "environment";
}

/**
 * Initial constraints: front camera by default, ~720p ideal (never exact, so
 * low-powered devices can downscale), flexible frame rate, no audio.
 */
export function buildVideoConstraints(
  options: VideoConstraintOptions = {},
): MediaStreamConstraints {
  const { deviceId = null, facingMode = "user" } = options;
  const video: MediaTrackConstraints = {
    width: { ideal: 1280 },
    height: { ideal: 720 },
    frameRate: { ideal: 30, max: 60 },
  };

  if (deviceId) {
    video.deviceId = { exact: deviceId };
  } else {
    video.facingMode = { ideal: facingMode };
  }

  return { audio: false, video };
}

export async function requestCameraStream(
  constraints: MediaStreamConstraints,
  mediaDevices: Pick<MediaDevices, "getUserMedia"> = navigator.mediaDevices,
): Promise<MediaStream> {
  if (!isCameraSupported(mediaDevices)) {
    throw new CameraError("unsupported", "getUserMedia is not available.");
  }
  return mediaDevices.getUserMedia(constraints);
}

/** Stop every track (video and audio) so the camera hardware is released. */
export function stopStream(stream: MediaStream | null | undefined): void {
  stream?.getTracks().forEach((track) => {
    track.stop();
  });
}

/**
 * Enumerate video inputs. Labels are empty until permission is granted, so
 * unnamed cameras get a positional fallback label.
 */
export async function listVideoInputDevices(
  mediaDevices: Pick<MediaDevices, "enumerateDevices"> = navigator.mediaDevices,
): Promise<CameraDevice[]> {
  if (typeof mediaDevices?.enumerateDevices !== "function") return [];
  const devices = await mediaDevices.enumerateDevices();
  let cameraNumber = 0;
  return devices
    .filter((device) => device.kind === "videoinput")
    .map((device) => {
      cameraNumber += 1;
      return {
        deviceId: device.deviceId,
        label: device.label || `Camera ${cameraNumber}`,
      };
    });
}

/** Resolve once the video element has metadata, or reject on error/early detach. */
export function waitForVideoMetadata(video: HTMLVideoElement): Promise<void> {
  if (video.readyState >= VIDEO_HAVE_METADATA && video.videoWidth > 0) {
    return Promise.resolve();
  }

  return new Promise<void>((resolve, reject) => {
    const cleanup = () => {
      video.removeEventListener("loadedmetadata", onLoadedMetadata);
      video.removeEventListener("error", onVideoError);
      video.removeEventListener("emptied", onEmptied);
    };
    function onLoadedMetadata() {
      cleanup();
      resolve();
    }
    function onVideoError() {
      cleanup();
      reject(new CameraError("playback", "The camera preview could not be loaded."));
    }
    function onEmptied() {
      // srcObject was cleared (e.g. the user stopped the camera mid-attach).
      cleanup();
      reject(new CameraError("interrupted", "The camera preview was detached."));
    }
    video.addEventListener("loadedmetadata", onLoadedMetadata, { once: true });
    video.addEventListener("error", onVideoError, { once: true });
    video.addEventListener("emptied", onEmptied, { once: true });
  });
}

/** Attach the stream, wait for metadata, then start playback. */
export async function attachStreamToVideo(
  video: HTMLVideoElement,
  stream: MediaStream,
): Promise<void> {
  video.srcObject = stream;
  await waitForVideoMetadata(video);
  try {
    await video.play();
  } catch (cause) {
    throw new CameraError("playback", "The camera preview could not be started.", { cause });
  }
}

/** Detach the stream from the video element (does not stop tracks). */
export function detachStreamFromVideo(video: HTMLVideoElement | null | undefined): void {
  if (!video) return;
  video.pause();
  video.srcObject = null;
}
