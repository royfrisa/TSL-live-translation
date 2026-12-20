/**
 * Canvas overlay rendering for landmark frames.
 *
 * The video is displayed with `object-fit: cover`, so normalized landmarks are
 * mapped through an equivalent cover transform. The overlay canvas shares the
 * video's CSS mirroring; landmark coordinates themselves are never mirrored,
 * and handedness labels are never swapped.
 */

import type { LandmarkFrame, NormalizedLandmark, PoseLandmarkResult } from "./types";

export interface CoverTransform {
  scale: number;
  offsetX: number;
  offsetY: number;
}

/** Replicates CSS `object-fit: cover` for a canvas of the given CSS size. */
export function computeCoverTransform(
  videoWidth: number,
  videoHeight: number,
  canvasWidth: number,
  canvasHeight: number,
): CoverTransform | null {
  if (videoWidth <= 0 || videoHeight <= 0 || canvasWidth <= 0 || canvasHeight <= 0) {
    return null;
  }
  const scale = Math.max(canvasWidth / videoWidth, canvasHeight / videoHeight);
  return {
    scale,
    offsetX: (canvasWidth - videoWidth * scale) / 2,
    offsetY: (canvasHeight - videoHeight * scale) / 2,
  };
}

/** MediaPipe hand topology (21 landmarks). */
export const HAND_CONNECTIONS: ReadonlyArray<readonly [number, number]> = [
  [0, 1], [1, 2], [2, 3], [3, 4],
  [0, 5], [5, 6], [6, 7], [7, 8],
  [5, 9], [9, 10], [10, 11], [11, 12],
  [9, 13], [13, 14], [14, 15], [15, 16],
  [13, 17], [17, 18], [18, 19], [19, 20],
  [0, 17],
];

/** Upper-body subset relevant to signing: shoulders, elbows, wrists, hips. */
export const POSE_UPPER_BODY_CONNECTIONS: ReadonlyArray<readonly [number, number]> = [
  [11, 12], [11, 13], [13, 15], [12, 14], [14, 16],
  [11, 23], [12, 24], [23, 24],
];

export const POSE_UPPER_BODY_LANDMARKS: readonly number[] = [11, 12, 13, 14, 15, 16, 23, 24];

const HAND_COLORS: Record<string, string> = {
  Left: "#ff7a59",
  Right: "#4cc9f0",
};
const UNKNOWN_HAND_COLOR = "#e6edf3";
const POSE_COLOR = "#7bd88f";
const FACE_COLOR = "#ffd166";

/** Pose points below this visibility are not drawn (value is preserved in data). */
const POSE_DRAW_VISIBILITY_THRESHOLD = 0.5;

interface Point {
  x: number;
  y: number;
}

export interface OverlayOptions {
  showFace: boolean;
}

function toPoint(
  landmark: NormalizedLandmark,
  transform: CoverTransform,
  videoWidth: number,
  videoHeight: number,
): Point {
  return {
    x: transform.offsetX + landmark.x * videoWidth * transform.scale,
    y: transform.offsetY + landmark.y * videoHeight * transform.scale,
  };
}

function toPoints(
  landmarks: NormalizedLandmark[],
  transform: CoverTransform,
  videoWidth: number,
  videoHeight: number,
): Point[] {
  return landmarks.map((landmark) => toPoint(landmark, transform, videoWidth, videoHeight));
}

function drawConnections(
  context: CanvasRenderingContext2D,
  points: Point[],
  connections: ReadonlyArray<readonly [number, number]>,
  color: string,
  lineWidth: number,
): void {
  context.strokeStyle = color;
  context.lineWidth = lineWidth;
  context.beginPath();
  for (const [start, end] of connections) {
    const from = points[start];
    const to = points[end];
    if (!from || !to) continue;
    if (!Number.isFinite(from.x) || !Number.isFinite(to.x)) continue;
    context.moveTo(from.x, from.y);
    context.lineTo(to.x, to.y);
  }
  context.stroke();
}

function drawPoints(
  context: CanvasRenderingContext2D,
  points: Point[],
  color: string,
  radius: number,
): void {
  context.fillStyle = color;
  for (const point of points) {
    if (!Number.isFinite(point.x)) continue;
    context.beginPath();
    context.arc(point.x, point.y, radius, 0, Math.PI * 2);
    context.fill();
  }
}

function visiblePosePoints(pose: PoseLandmarkResult, points: Point[]): Point[] {
  return points.map((point, index) => {
    const landmark = pose.landmarks[index];
    if (landmark && landmark.visibility !== null && landmark.visibility < POSE_DRAW_VISIBILITY_THRESHOLD) {
      return { x: Number.NaN, y: Number.NaN };
    }
    return point;
  });
}

export function drawLandmarkOverlay(
  canvas: HTMLCanvasElement,
  frame: LandmarkFrame,
  options: OverlayOptions,
): void {
  const context = canvas.getContext("2d");
  if (!context) return;

  const cssWidth = canvas.clientWidth;
  const cssHeight = canvas.clientHeight;
  if (cssWidth <= 0 || cssHeight <= 0) return;

  const dpr = typeof window !== "undefined" && window.devicePixelRatio ? window.devicePixelRatio : 1;
  const pixelWidth = Math.round(cssWidth * dpr);
  const pixelHeight = Math.round(cssHeight * dpr);
  if (canvas.width !== pixelWidth) canvas.width = pixelWidth;
  if (canvas.height !== pixelHeight) canvas.height = pixelHeight;

  context.setTransform(dpr, 0, 0, dpr, 0, 0);
  context.clearRect(0, 0, cssWidth, cssHeight);

  const transform = computeCoverTransform(
    frame.video.width,
    frame.video.height,
    cssWidth,
    cssHeight,
  );
  if (!transform) return;

  for (const hand of frame.hands) {
    const color = HAND_COLORS[hand.handedness.label ?? ""] ?? UNKNOWN_HAND_COLOR;
    const points = toPoints(hand.landmarks, transform, frame.video.width, frame.video.height);
    drawConnections(context, points, HAND_CONNECTIONS, color, 3);
    drawPoints(context, points, color, 3);
  }

  if (frame.pose) {
    const points = visiblePosePoints(
      frame.pose,
      toPoints(frame.pose.landmarks, transform, frame.video.width, frame.video.height),
    );
    drawConnections(context, points, POSE_UPPER_BODY_CONNECTIONS, POSE_COLOR, 2);
    drawPoints(
      context,
      POSE_UPPER_BODY_LANDMARKS.map((index) => points[index]).filter(
        (point): point is Point => point !== undefined,
      ),
      POSE_COLOR,
      3,
    );
  }

  if (options.showFace && frame.face) {
    const points = toPoints(frame.face.landmarks, transform, frame.video.width, frame.video.height);
    // Sparse dots keep 478-point faces cheap while still showing alignment.
    drawPoints(
      context,
      points.filter((_, index) => index % 2 === 0),
      FACE_COLOR,
      1,
    );
  }
}
