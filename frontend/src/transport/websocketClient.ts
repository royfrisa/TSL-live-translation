/**
 * WebSocket client for the landmark stream.
 *
 * Owns one socket, the connection state machine, bounded reconnection with
 * exponential backoff, and send-side backpressure. Server messages are
 * validated before being handed to listeners.
 */

import { parseServerMessage } from "./messageValidation";
import type { ServerMessage } from "./messageTypes";
import type { ConnectionState } from "./streamTypes";

export const DEFAULT_WS_URL = "ws://127.0.0.1:8000/ws/landmarks";

/** WebSocket URL from the shared root .env (public value, never a secret). */
export function getWebSocketUrl(): string {
  const configured: unknown = import.meta.env.VITE_WS_URL;
  if (typeof configured === "string" && configured.trim().length > 0) {
    return configured.trim();
  }
  return DEFAULT_WS_URL;
}

/** Stream ids match ^[A-Za-z0-9_-]{8,64}$ on the backend. */
export function createStreamId(random: () => number = Math.random): string {
  const segment = () => Math.floor(random() * 36 ** 6).toString(36).padStart(6, "0");
  return `stream-${segment()}${segment()}`;
}

/** Minimal WebSocket surface so tests can supply a fake socket. */
export interface WebSocketLike {
  readonly readyState: number;
  readonly bufferedAmount: number;
  onopen: ((event: Event) => void) | null;
  onclose: ((event: CloseEvent) => void) | null;
  onerror: ((event: Event) => void) | null;
  onmessage: ((event: MessageEvent) => void) | null;
  send(data: string): void;
  close(code?: number, reason?: string): void;
}

export type SocketFactory = (url: string) => WebSocketLike;

export const WS_OPEN = 1;

export const browserSocketFactory: SocketFactory = (url) =>
  new WebSocket(url) as unknown as WebSocketLike;

export interface ReconnectPolicy {
  maxAttempts: number;
  baseDelayMs: number;
  maxDelayMs: number;
}

/** Bounded retries: never reconnects forever. */
export const DEFAULT_RECONNECT_POLICY: ReconnectPolicy = {
  maxAttempts: 5,
  baseDelayMs: 500,
  maxDelayMs: 8000,
};

export interface WebSocketClientOptions {
  url?: string;
  socketFactory?: SocketFactory;
  /** Send is refused (dropped) above this buffered amount. */
  maxBufferedBytes?: number;
  reconnect?: ReconnectPolicy;
  createStreamId?: () => string;
  onStateChange?: (state: ConnectionState) => void;
  onMessage?: (message: ServerMessage) => void;
  onInvalidMessage?: (raw: string) => void;
  /** A new id per successful connection; null when the socket closes. */
  onStreamIdChange?: (streamId: string | null) => void;
}

export type SendResult = "sent" | "dropped" | "not_connected";

export interface WebSocketClient {
  connect(): void;
  disconnect(): void;
  reconnect(): void;
  getState(): ConnectionState;
  getStreamId(): string | null;
  getBufferedAmount(): number;
  send(payload: string): SendResult;
}

export const DEFAULT_MAX_BUFFERED_BYTES = 64 * 1024;

export function createWebSocketClient(options: WebSocketClientOptions = {}): WebSocketClient {
  const {
    url = getWebSocketUrl(),
    socketFactory = browserSocketFactory,
    maxBufferedBytes = DEFAULT_MAX_BUFFERED_BYTES,
    reconnect: reconnectPolicy = DEFAULT_RECONNECT_POLICY,
    createStreamId: makeStreamId = createStreamId,
    onStateChange,
    onMessage,
    onInvalidMessage,
    onStreamIdChange,
  } = options;

  let state: ConnectionState = "disconnected";
  let socket: WebSocketLike | null = null;
  let streamId: string | null = null;
  let attempts = 0;
  let reconnectTimer: ReturnType<typeof setTimeout> | null = null;
  let explicitClose = false;

  function setState(next: ConnectionState): void {
    if (state === next) return;
    state = next;
    onStateChange?.(next);
  }

  function setStreamId(next: string | null): void {
    streamId = next;
    onStreamIdChange?.(next);
  }

  function clearReconnectTimer(): void {
    if (reconnectTimer !== null) {
      clearTimeout(reconnectTimer);
      reconnectTimer = null;
    }
  }

  function detachSocket(target: WebSocketLike): void {
    target.onopen = null;
    target.onclose = null;
    target.onerror = null;
    target.onmessage = null;
  }

  function scheduleReconnect(): void {
    if (attempts >= reconnectPolicy.maxAttempts) {
      setState("error");
      return;
    }
    attempts += 1;
    const delay = Math.min(reconnectPolicy.baseDelayMs * 2 ** (attempts - 1), reconnectPolicy.maxDelayMs);
    setState("reconnecting");
    reconnectTimer = setTimeout(() => {
      reconnectTimer = null;
      openSocket();
    }, delay);
  }

  function openSocket(): void {
    if (socket) return; // never two simultaneous connections
    explicitClose = false;
    setState(attempts > 0 ? "reconnecting" : "connecting");

    let created: WebSocketLike;
    try {
      created = socketFactory(url);
    } catch {
      setState("error");
      return;
    }
    socket = created;

    created.onopen = () => {
      attempts = 0;
      setState("connected");
      setStreamId(makeStreamId());
    };
    created.onmessage = (event) => {
      if (typeof event.data !== "string") {
        onInvalidMessage?.(String(event.data));
        return;
      }
      const message = parseServerMessage(event.data);
      if (!message) {
        onInvalidMessage?.(event.data);
        return;
      }
      onMessage?.(message);
    };
    created.onerror = () => {
      // Browsers fire "error" before "close"; close drives reconnection.
    };
    created.onclose = (event) => {
      detachSocket(created);
      if (socket === created) socket = null;
      setStreamId(null);

      if (explicitClose) {
        setState("disconnected");
        return;
      }
      if (event.code === 1008) {
        // Server policy rejection (e.g. origin): retrying will not help.
        setState("error");
        return;
      }
      scheduleReconnect();
    };
  }

  function connect(): void {
    if (state === "connecting" || state === "connected" || state === "reconnecting") return;
    attempts = 0;
    clearReconnectTimer();
    openSocket();
  }

  function disconnect(): void {
    explicitClose = true;
    clearReconnectTimer();
    attempts = 0;
    const current = socket;
    socket = null;
    if (current) {
      detachSocket(current);
      try {
        current.close(1000, "client disconnect");
      } catch {
        // Already closed.
      }
    }
    setStreamId(null);
    setState("disconnected");
  }

  function reconnect(): void {
    disconnect();
    attempts = 0;
    openSocket();
  }

  function send(payload: string): SendResult {
    if (!socket || state !== "connected" || socket.readyState !== WS_OPEN) {
      return "not_connected";
    }
    if (socket.bufferedAmount > maxBufferedBytes) return "dropped";
    socket.send(payload);
    return "sent";
  }

  return {
    connect,
    disconnect,
    reconnect,
    getState: () => state,
    getStreamId: () => streamId,
    getBufferedAmount: () => socket?.bufferedAmount ?? 0,
    send,
  };
}
