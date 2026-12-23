/**
 * Stream controller: turns the landmark frame stream into bounded WebSocket
 * traffic.
 *
 * Bounded "latest-frame-wins" policy: there is no application queue. A frame
 * is sent only when the socket is connected, the transmission interval has
 * elapsed, and the socket's own buffer is below the limit. Any frame that
 * cannot be sent is dropped and counted; the next (newest) frame is sent as
 * soon as capacity returns. Sequence numbers increase only for sent frames.
 */

import type { LandmarkFrame } from "../mediapipe/types";
import { isFrameEligible, mapLandmarkFrame } from "./frameMapper";
import { validateLandmarkFrameMessage } from "./messageValidation";
import type { ServerMessage, StreamErrorMessage } from "./messageTypes";
import {
  DEFAULT_STREAM_MAX_FPS,
  MAX_TRACKED_ACKS,
  emptyStreamStats,
  type StreamStats,
} from "./streamTypes";
import type { ConnectionState } from "./streamTypes";
import type { SendResult } from "./websocketClient";

export interface StreamControllerClient {
  send(payload: string): SendResult;
  getState(): ConnectionState;
  getStreamId(): string | null;
  getBufferedAmount(): number;
}

export interface StreamControllerOptions {
  subscribe: (listener: (frame: LandmarkFrame) => void) => () => void;
  client: StreamControllerClient;
  maxSendFps?: number;
  /** Read at send time so consent changes apply without re-creating the stream. */
  shareFaceData?: () => boolean;
  includeFaceLandmarks?: boolean;
  now?: () => number;
  onStats?: (stats: StreamStats) => void;
  statsIntervalMs?: number;
  onServerError?: (message: StreamErrorMessage) => void;
}

export interface StreamController {
  start(): void;
  stop(): void;
  getStats(): StreamStats;
  handleServerMessage(message: ServerMessage): void;
}

export const MAX_BUFFERED_BYTES = 64 * 1024;

function average(values: number[]): number | null {
  if (values.length === 0) return null;
  return values.reduce((sum, value) => sum + value, 0) / values.length;
}

function byteLength(value: string): number {
  if (typeof TextEncoder !== "undefined") return new TextEncoder().encode(value).length;
  return value.length;
}

export function createStreamController(options: StreamControllerOptions): StreamController {
  const {
    subscribe,
    client,
    maxSendFps = DEFAULT_STREAM_MAX_FPS,
    shareFaceData = () => false,
    includeFaceLandmarks = false,
    now = () => performance.now(),
    onStats,
    statsIntervalMs = 250,
    onServerError,
  } = options;

  const minIntervalMs = 1000 / maxSendFps;
  const stats = emptyStreamStats();
  const payloadSizes: number[] = [];
  const ackLatencies: number[] = [];
  const sentAtBySequence = new Map<number, number>();

  let unsubscribe: (() => void) | null = null;
  let active = false;
  let sequence = 0;
  let currentStreamId: string | null = null;
  let lastSentAt = Number.NEGATIVE_INFINITY;
  let lastPublishedAt = Number.NEGATIVE_INFINITY;

  function snapshot(): StreamStats {
    return {
      ...stats,
      averagePayloadBytes: average(payloadSizes),
      averageAckLatencyMs: average(ackLatencies),
    };
  }

  function publish(force = false): void {
    if (!onStats) return;
    const nowMs = now();
    if (!force && nowMs - lastPublishedAt < statsIntervalMs) return;
    lastPublishedAt = nowMs;
    onStats(snapshot());
  }

  function resetForStream(streamId: string | null): void {
    currentStreamId = streamId;
    sequence = 0;
    sentAtBySequence.clear();
    lastSentAt = Number.NEGATIVE_INFINITY;
  }

  function handleFrame(frame: LandmarkFrame): void {
    // Ignore frames delivered after stop() by a source that still had one queued.
    if (!active) return;
    stats.framesReceived += 1;
    const consent = shareFaceData();
    if (!isFrameEligible(frame, consent)) return;
    stats.framesEligible += 1;

    const streamId = client.getStreamId();
    if (streamId !== currentStreamId) resetForStream(streamId);

    if (!streamId || client.getState() !== "connected") {
      stats.framesDropped += 1;
      publish();
      return;
    }
    const nowMs = now();
    if (nowMs - lastSentAt < minIntervalMs) {
      stats.framesDropped += 1;
      publish();
      return;
    }
    if (client.getBufferedAmount() > MAX_BUFFERED_BYTES) {
      stats.framesDropped += 1;
      publish();
      return;
    }

    const message = mapLandmarkFrame(frame, {
      streamId,
      sequence,
      shareFaceData: consent,
      includeFaceLandmarks,
      capturedAtMs: Math.round(nowMs),
    });
    if (!message) {
      stats.framesDropped += 1;
      publish();
      return;
    }

    const validation = validateLandmarkFrameMessage(message);
    if (!validation.ok) {
      stats.framesInvalid += 1;
      publish();
      return;
    }

    const serialized = JSON.stringify(validation.value);
    if (client.send(serialized) !== "sent") {
      stats.framesDropped += 1;
      publish();
      return;
    }

    stats.framesSent += 1;
    lastSentAt = nowMs;
    stats.lastPayloadBytes = byteLength(serialized);
    stats.maxPayloadBytes = Math.max(stats.maxPayloadBytes, stats.lastPayloadBytes);
    payloadSizes.push(stats.lastPayloadBytes);
    if (payloadSizes.length > 60) payloadSizes.shift();
    sentAtBySequence.set(sequence, nowMs);
    while (sentAtBySequence.size > MAX_TRACKED_ACKS) {
      const oldest = sentAtBySequence.keys().next().value;
      if (oldest === undefined) break;
      sentAtBySequence.delete(oldest);
    }
    sequence += 1;
    publish();
  }

  function start(): void {
    if (unsubscribe) return;
    active = true;
    unsubscribe = subscribe(handleFrame);
  }

  function stop(): void {
    active = false;
    unsubscribe?.();
    unsubscribe = null;
    sentAtBySequence.clear();
    lastSentAt = Number.NEGATIVE_INFINITY;
  }

  function handleServerMessage(message: ServerMessage): void {
    if (message.type === "frame_ack") {
      stats.framesAcknowledged += 1;
      const sentAt = sentAtBySequence.get(message.acknowledged_sequence);
      if (sentAt !== undefined) {
        sentAtBySequence.delete(message.acknowledged_sequence);
        const latency = Math.max(0, now() - sentAt);
        stats.lastAckLatencyMs = latency;
        ackLatencies.push(latency);
        if (ackLatencies.length > 60) ackLatencies.shift();
      }
      publish(true);
    } else if (message.type === "sign_prediction") {
      // A prediction is not a recognition guarantee; mock events stay labelled.
      stats.predictionsReceived += 1;
      stats.lastPredictionStatus = message.status;
      stats.lastPredictionGloss = message.gloss_id;
      publish(true);
    } else if (message.type === "caption_update") {
      stats.captionsReceived += 1;
      stats.lastCaptionStatus = message.caption_status;
      stats.lastCaptionGloss = message.gloss_id;
      publish(true);
    } else {
      onServerError?.(message);
    }
  }

  return {
    start,
    stop,
    getStats: snapshot,
    handleServerMessage,
  };
}
