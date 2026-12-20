/**
 * Landmark processing hook.
 *
 * Responsibilities:
 * - Initialize the landmarkers while enabled, each model independently.
 * - Run a throttled, non-overlapping detection loop over the live <video>.
 * - Keep per-frame results in refs (canvas drawing) and publish only a small
 *   summary + statistics to React state at a low rate.
 * - Clean up frame callbacks and close MediaPipe tasks on stop/unmount.
 */

import { useCallback, useEffect, useRef, useState } from "react";
import type { RefObject } from "react";

import { buildLandmarkFrame } from "./convertResults";
import { createFrameSource, shouldProcessFrame } from "./frameScheduler";
import {
  closeLandmarkerSet,
  createLandmarkerSet,
  detectLandmarks,
} from "./landmarkerAdapter";
import type { LandmarkerHandles } from "./landmarkerAdapter";
import { DEFAULT_MAX_FPS, getModelUrls } from "./mediapipeConfig";
import { mediapipeFactories } from "./mediapipeLandmarkers";
import type {
  LandmarkFrame,
  LandmarkModel,
  LandmarkStats,
  LandmarkSummary,
  ModelStatus,
} from "./types";

export interface UseLandmarksOptions {
  /** True while the camera is active. Models only load and run while enabled. */
  enabled: boolean;
  faceEnabled: boolean;
  maxFps?: number;
}

export interface UseLandmarksResult {
  modelStatuses: Record<LandmarkModel, ModelStatus>;
  summary: LandmarkSummary | null;
  stats: LandmarkStats;
  /** Per-frame stream for the canvas overlay; does not trigger React renders. */
  subscribe: (listener: (frame: LandmarkFrame) => void) => () => void;
  getLatestFrame: () => LandmarkFrame | null;
}

const PUBLISH_INTERVAL_MS = 200;
const LATENCY_WINDOW = 30;
const MODEL_NAMES: LandmarkModel[] = ["hand", "pose", "face"];

const DEVICE_INFO = {
  userAgent: typeof navigator === "undefined" ? "" : navigator.userAgent,
  platform: typeof navigator === "undefined" ? "" : navigator.platform,
};

function emptyStats(): LandmarkStats {
  return {
    initMs: {},
    averageLatencyMs: null,
    fps: 0,
    processedFrames: 0,
    handDetectionRate: null,
    poseDetectionRate: null,
    faceDetectionRate: null,
    device: DEVICE_INFO,
  };
}

function average(values: number[]): number | null {
  if (values.length === 0) return null;
  return values.reduce((sum, value) => sum + value, 0) / values.length;
}

function rate(hits: number, total: number): number | null {
  return total > 0 ? hits / total : null;
}

export function useLandmarks(
  videoRef: RefObject<HTMLVideoElement | null>,
  options: UseLandmarksOptions,
): UseLandmarksResult {
  const { enabled, faceEnabled } = options;
  const maxFps = options.maxFps ?? DEFAULT_MAX_FPS;

  const [modelStatuses, setModelStatuses] = useState<Record<LandmarkModel, ModelStatus>>({
    hand: "disabled",
    pose: "disabled",
    face: "disabled",
  });
  const [summary, setSummary] = useState<LandmarkSummary | null>(null);
  const [stats, setStats] = useState<LandmarkStats>(emptyStats);

  const handlesRef = useRef<LandmarkerHandles>({ hand: null, pose: null, face: null });
  const latestFrameRef = useRef<LandmarkFrame | null>(null);
  const listenersRef = useRef(new Set<(frame: LandmarkFrame) => void>());
  const activeModelsRef = useRef<LandmarkModel[]>([]);
  const initMsRef = useRef<LandmarkStats["initMs"]>({});
  const lastMediaTimeRef = useRef<number | null>(null);
  const lastProcessedAtRef = useRef(0);
  const lastTimestampRef = useRef(0);
  const frameIdRef = useRef(0);
  const inFlightRef = useRef(false);
  const latencyWindowRef = useRef<number[]>([]);
  const frameTimesRef = useRef<number[]>([]);
  const detectionRef = useRef({ frames: 0, handHits: 0, poseHits: 0, faceHits: 0 });
  const lastPublishedAtRef = useRef(0);

  // ---- Model initialization (independent per model) -------------------------
  useEffect(() => {
    if (!enabled) return;

    let disposed = false;

    async function run() {
      const result = await createLandmarkerSet({
        modelUrls: getModelUrls(),
        enableFace: faceEnabled,
        factories: mediapipeFactories,
      });

      if (disposed) {
        closeLandmarkerSet(result.handles);
        return;
      }

      handlesRef.current = result.handles;
      activeModelsRef.current = MODEL_NAMES.filter((model) => result.handles[model] !== null);
      initMsRef.current = result.initMs;
      setModelStatuses(result.statuses);
      setStats((previous) => ({ ...previous, initMs: result.initMs }));
    }

    void run();

    return () => {
      disposed = true;
      closeLandmarkerSet(handlesRef.current);
      handlesRef.current = { hand: null, pose: null, face: null };
      activeModelsRef.current = [];
    };
  }, [enabled, faceEnabled]);

  // ---- Frame processing loop ------------------------------------------------
  const processFrame = useCallback(
    (now: number, mediaTime: number | null) => {
      const video = videoRef.current;
      if (!video) return;

      const handles = handlesRef.current;
      const hasLandmarker = handles.hand !== null || handles.pose !== null || handles.face !== null;
      const shouldProcess = shouldProcessFrame({
        paused: video.paused,
        ended: video.ended,
        readyState: video.readyState,
        mediaTime,
        currentTime: video.currentTime,
        lastMediaTime: lastMediaTimeRef.current,
        lastProcessedAt: lastProcessedAtRef.current,
        now,
        minIntervalMs: 1000 / maxFps,
        inFlight: inFlightRef.current,
        hasLandmarker,
      });
      if (!shouldProcess) return;

      lastMediaTimeRef.current = mediaTime ?? video.currentTime;
      lastProcessedAtRef.current = now;
      inFlightRef.current = true;

      try {
        // MediaPipe requires strictly increasing timestamps per task.
        const timestamp = Math.max(lastTimestampRef.current + 1, Math.round(now));
        lastTimestampRef.current = timestamp;

        const startedAt = performance.now();
        const { results, errors } = detectLandmarks(handles, video, timestamp);
        const latencyMs = performance.now() - startedAt;

        for (const model of errors) {
          closeLandmarkerSet({
            hand: model === "hand" ? handles.hand : null,
            pose: model === "pose" ? handles.pose : null,
            face: model === "face" ? handles.face : null,
          });
          if (model === "hand") handles.hand = null;
          if (model === "pose") handles.pose = null;
          if (model === "face") handles.face = null;
          activeModelsRef.current = activeModelsRef.current.filter((name) => name !== model);
          setModelStatuses((previous) => ({ ...previous, [model]: "error" }));
        }

        const frame = buildLandmarkFrame({
          frameId: frameIdRef.current++,
          timestampMs: timestamp,
          videoWidth: video.videoWidth,
          videoHeight: video.videoHeight,
          handResult: results.hand ?? null,
          poseResult: results.pose ?? null,
          faceResult: results.face ?? null,
          latencyMs,
          activeModels: activeModelsRef.current,
        });
        latestFrameRef.current = frame;

        for (const listener of listenersRef.current) {
          try {
            listener(frame);
          } catch {
            // A broken overlay listener must not stop processing.
          }
        }

        // ---- Statistics (measured, never estimated) ----
        const latencies = latencyWindowRef.current;
        latencies.push(latencyMs);
        if (latencies.length > LATENCY_WINDOW) latencies.shift();

        const frameTimes = frameTimesRef.current;
        frameTimes.push(now);
        while (frameTimes.length > 0 && frameTimes[0] < now - 1000) frameTimes.shift();

        const detection = detectionRef.current;
        detection.frames += 1;
        if (frame.detection.handCount > 0) detection.handHits += 1;
        if (frame.detection.poseDetected) detection.poseHits += 1;
        if (frame.detection.faceDetected) detection.faceHits += 1;

        if (now - lastPublishedAtRef.current >= PUBLISH_INTERVAL_MS) {
          lastPublishedAtRef.current = now;
          const faceActive = activeModelsRef.current.includes("face");
          setSummary({
            frameId: frame.frameId,
            timestampMs: frame.timestampMs,
            handCount: frame.detection.handCount,
            handedness: frame.hands.map((hand) => hand.handedness.label),
            poseDetected: frame.detection.poseDetected,
            faceDetected: frame.detection.faceDetected,
            latencyMs: Math.round(latencyMs),
          });
          setStats({
            initMs: initMsRef.current,
            averageLatencyMs: average(latencies),
            fps: frameTimes.length,
            processedFrames: detection.frames,
            handDetectionRate: rate(detection.handHits, detection.frames),
            poseDetectionRate: rate(detection.poseHits, detection.frames),
            faceDetectionRate: faceActive ? rate(detection.faceHits, detection.frames) : null,
            device: DEVICE_INFO,
          });
        }
      } finally {
        inFlightRef.current = false;
      }
    },
    [maxFps, videoRef],
  );

  useEffect(() => {
    const video = videoRef.current;
    if (!enabled || !video) return;

    const source = createFrameSource(video);
    let cancelled = false;
    let handle = 0;

    const tick = (now: number, mediaTime: number | null) => {
      if (cancelled) return;
      try {
        processFrame(now, mediaTime);
      } finally {
        // Always re-arm: a thrown error must not stop the loop silently.
        if (!cancelled) handle = source.request(tick);
      }
    };

    handle = source.request(tick);

    return () => {
      cancelled = true;
      source.cancel(handle);
    };
  }, [enabled, processFrame, videoRef]);

  // ---- External access ------------------------------------------------------
  const subscribe = useCallback((listener: (frame: LandmarkFrame) => void) => {
    listenersRef.current.add(listener);
    return () => {
      listenersRef.current.delete(listener);
    };
  }, []);

  const getLatestFrame = useCallback(() => latestFrameRef.current, []);

  return { modelStatuses, summary, stats, subscribe, getLatestFrame };
}
