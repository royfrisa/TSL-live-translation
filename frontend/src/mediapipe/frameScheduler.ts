/**
 * Frame scheduling and the pure "should this frame be processed?" decision.
 *
 * requestVideoFrameCallback is preferred (it fires once per decoded frame and
 * exposes mediaTime); requestAnimationFrame is the fallback.
 */

export interface FrameSource {
  request(callback: (now: number, mediaTime: number | null) => void): number;
  cancel(handle: number): void;
}

export function createFrameSource(video: HTMLVideoElement): FrameSource {
  if (typeof video.requestVideoFrameCallback === "function") {
    return {
      request: (callback) =>
        video.requestVideoFrameCallback((now, metadata) => callback(now, metadata.mediaTime)),
      cancel: (handle) => video.cancelVideoFrameCallback(handle),
    };
  }

  return {
    request: (callback) => window.requestAnimationFrame((now) => callback(now, null)),
    cancel: (handle) => window.cancelAnimationFrame(handle),
  };
}

export interface FrameDecisionInput {
  paused: boolean;
  ended: boolean;
  /** HTMLMediaElement.readyState; 2 (HAVE_CURRENT_DATA) is the minimum. */
  readyState: number;
  mediaTime: number | null;
  currentTime: number;
  lastMediaTime: number | null;
  lastProcessedAt: number;
  now: number;
  minIntervalMs: number;
  inFlight: boolean;
  hasLandmarker: boolean;
}

/**
 * Process a frame only when the video is playing, a landmarker exists, the
 * frame is new, the throttle interval elapsed, and no inference is in flight.
 */
export function shouldProcessFrame(input: FrameDecisionInput): boolean {
  if (input.paused || input.ended || input.readyState < 2) return false;
  if (!input.hasLandmarker || input.inFlight) return false;
  if (input.now - input.lastProcessedAt < input.minIntervalMs) return false;

  const frameTime = input.mediaTime ?? input.currentTime;
  if (frameTime === input.lastMediaTime) return false;
  return true;
}
