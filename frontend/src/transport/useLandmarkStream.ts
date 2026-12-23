/**
 * Binds the landmark output to the WebSocket transport.
 *
 * One client/controller pair is created for the component lifetime. Streaming
 * starts only when `enabled` (camera active and a landmarker ready) and stops
 * on disable/unmount. Connection state is transport-only; it is never mixed
 * with backend health or model readiness.
 */

import { useCallback, useEffect, useRef, useState } from "react";

import type { LandmarkFrame } from "../mediapipe/types";
import type { CaptionUpdateMessage, ServerMessage } from "./messageTypes";
import { createStreamController } from "./streamController";
import type { StreamController } from "./streamController";
import { emptyStreamStats, type ConnectionState, type StreamStats } from "./streamTypes";
import { createWebSocketClient, getWebSocketUrl } from "./websocketClient";
import type { WebSocketClient } from "./websocketClient";

export interface UseLandmarkStreamOptions {
  enabled: boolean;
  subscribe: (listener: (frame: LandmarkFrame) => void) => () => void;
  /** Explicit user consent for transmitting face-derived data. */
  shareFaceData: boolean;
  /** Receives validated caption events (history/presentation lives elsewhere). */
  onCaption?: (message: CaptionUpdateMessage) => void;
}

export interface UseLandmarkStreamResult {
  connectionState: ConnectionState;
  stats: StreamStats;
  serverError: string | null;
  connect: () => void;
  disconnect: () => void;
  reconnect: () => void;
}

const STATS_PUBLISH_INTERVAL_MS = 200;

export function useLandmarkStream({
  enabled,
  subscribe,
  shareFaceData,
  onCaption,
}: UseLandmarkStreamOptions): UseLandmarkStreamResult {
  const [connectionState, setConnectionState] = useState<ConnectionState>("disconnected");
  const [stats, setStats] = useState<StreamStats>(emptyStreamStats);
  const [serverError, setServerError] = useState<string | null>(null);

  const clientRef = useRef<WebSocketClient | null>(null);
  const controllerRef = useRef<StreamController | null>(null);
  const shareFaceDataRef = useRef(shareFaceData);
  const onCaptionRef = useRef(onCaption);
  const lastStatsPublishedAtRef = useRef(0);

  useEffect(() => {
    shareFaceDataRef.current = shareFaceData;
  }, [shareFaceData]);

  useEffect(() => {
    onCaptionRef.current = onCaption;
  }, [onCaption]);

  useEffect(() => {
    const client = createWebSocketClient({
      url: getWebSocketUrl(),
      onStateChange: (next) => {
        setConnectionState(next);
        if (next === "connected") setServerError(null);
      },
      onMessage: (message: ServerMessage) => {
        controllerRef.current?.handleServerMessage(message);
        if (message.type === "caption_update") onCaptionRef.current?.(message);
        if (message.type === "error") setServerError(message.message);
      },
      onInvalidMessage: () =>
        setServerError("The backend sent a response the app could not read."),
    });

    const controller = createStreamController({
      subscribe,
      client,
      shareFaceData: () => shareFaceDataRef.current,
      onServerError: (message) => setServerError(message.message),
      onStats: (next) => {
        const nowMs = performance.now();
        if (nowMs - lastStatsPublishedAtRef.current < STATS_PUBLISH_INTERVAL_MS) return;
        lastStatsPublishedAtRef.current = nowMs;
        setStats(next);
      },
    });

    clientRef.current = client;
    controllerRef.current = controller;

    return () => {
      controller.stop();
      client.disconnect();
      clientRef.current = null;
      controllerRef.current = null;
    };
  }, [subscribe]);

  useEffect(() => {
    const client = clientRef.current;
    const controller = controllerRef.current;
    if (!client || !controller) return;

    if (enabled) {
      controller.start();
      client.connect();
    } else {
      controller.stop();
      client.disconnect();
    }
  }, [enabled]);

  const connect = useCallback(() => clientRef.current?.connect(), []);
  const disconnect = useCallback(() => clientRef.current?.disconnect(), []);
  const reconnect = useCallback(() => clientRef.current?.reconnect(), []);

  return { connectionState, stats, serverError, connect, disconnect, reconnect };
}
