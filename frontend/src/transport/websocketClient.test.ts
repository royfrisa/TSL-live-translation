import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import ackFixture from "../../../tests/fixtures/frame_ack_v1.json";
import {
  createStreamId,
  createWebSocketClient,
  DEFAULT_WS_URL,
  getWebSocketUrl,
  type WebSocketClient,
  type WebSocketLike,
} from "./websocketClient";
import type { ConnectionState } from "./streamTypes";
import type { ServerMessage } from "./messageTypes";

class FakeWebSocket implements WebSocketLike {
  static instances: FakeWebSocket[] = [];
  readyState = 0;
  bufferedAmount = 0;
  onopen: ((event: Event) => void) | null = null;
  onclose: ((event: CloseEvent) => void) | null = null;
  onerror: ((event: Event) => void) | null = null;
  onmessage: ((event: MessageEvent) => void) | null = null;
  readonly sent: string[] = [];

  constructor(readonly url: string) {
    FakeWebSocket.instances.push(this);
  }

  send(data: string): void {
    this.sent.push(data);
  }

  close(code = 1000): void {
    this.readyState = 3;
    this.onclose?.({ code } as CloseEvent);
  }

  // ---- test helpers ----
  open(): void {
    this.readyState = 1;
    this.onopen?.(new Event("open"));
  }

  serverClose(code = 1006): void {
    this.readyState = 3;
    this.onclose?.({ code } as CloseEvent);
  }

  receive(payload: unknown): void {
    this.onmessage?.({
      data: typeof payload === "string" ? payload : JSON.stringify(payload),
    } as MessageEvent);
  }
}

interface Harness {
  client: WebSocketClient;
  states: ConnectionState[];
  messages: ServerMessage[];
  invalid: string[];
  streamIds: Array<string | null>;
}

let streamCounter = 0;

function makeClient(overrides: Parameters<typeof createWebSocketClient>[0] = {}): Harness {
  const states: ConnectionState[] = [];
  const messages: ServerMessage[] = [];
  const invalid: string[] = [];
  const streamIds: Array<string | null> = [];
  const client = createWebSocketClient({
    url: "ws://test/ws/landmarks",
    socketFactory: (url) => new FakeWebSocket(url),
    createStreamId: () => `stream-test-${String(++streamCounter).padStart(2, "0")}`,
    reconnect: { maxAttempts: 3, baseDelayMs: 100, maxDelayMs: 400 },
    onStateChange: (state) => states.push(state),
    onMessage: (message) => messages.push(message),
    onInvalidMessage: (raw) => invalid.push(raw),
    onStreamIdChange: (id) => streamIds.push(id),
    ...overrides,
  });
  return { client, states, messages, invalid, streamIds };
}

function lastSocket(): FakeWebSocket {
  const socket = FakeWebSocket.instances.at(-1);
  if (!socket) throw new Error("no socket created");
  return socket;
}

beforeEach(() => {
  FakeWebSocket.instances = [];
  streamCounter = 0;
  vi.useFakeTimers();
});

afterEach(() => {
  vi.useRealTimers();
});

describe("URL helpers", () => {
  it("falls back to the local backend URL", () => {
    vi.stubEnv("VITE_WS_URL", "");
    expect(getWebSocketUrl()).toBe(DEFAULT_WS_URL);
    vi.unstubAllEnvs();
  });

  it("uses and trims VITE_WS_URL", () => {
    vi.stubEnv("VITE_WS_URL", " ws://example.test/ws ");
    expect(getWebSocketUrl()).toBe("ws://example.test/ws");
    vi.unstubAllEnvs();
  });

  it("creates contract-compatible stream ids", () => {
    for (const id of [createStreamId(), createStreamId(() => 0.5)]) {
      expect(id).toMatch(/^[A-Za-z0-9_-]{8,64}$/);
    }
  });
});

describe("connection lifecycle", () => {
  it("connects successfully and assigns a stream id", () => {
    const { client, states, streamIds } = makeClient();

    client.connect();
    expect(states).toEqual(["connecting"]);
    lastSocket().open();

    expect(client.getState()).toBe("connected");
    expect(client.getStreamId()).toBe("stream-test-01");
    expect(streamIds).toEqual(["stream-test-01"]);
  });

  it("prevents duplicate simultaneous connections", () => {
    const { client } = makeClient();

    client.connect();
    client.connect();
    lastSocket().open();
    client.connect();

    expect(FakeWebSocket.instances).toHaveLength(1);
  });

  it("explicit disconnect closes the socket, clears handlers and does not reconnect", () => {
    const { client, states } = makeClient();
    client.connect();
    const socket = lastSocket();
    socket.open();

    client.disconnect();

    expect(client.getState()).toBe("disconnected");
    expect(client.getStreamId()).toBeNull();
    expect(socket.onclose).toBeNull();
    expect(socket.onmessage).toBeNull();
    vi.advanceTimersByTime(10_000);
    expect(FakeWebSocket.instances).toHaveLength(1);
    expect(states.at(-1)).toBe("disconnected");
  });

  it("marks the connection as failed when a server rejects it with a policy close", () => {
    const { client } = makeClient();
    client.connect();
    lastSocket().open();

    lastSocket().serverClose(1008);

    expect(client.getState()).toBe("error");
    vi.advanceTimersByTime(10_000);
    expect(FakeWebSocket.instances).toHaveLength(1);
  });

  it("reconnects with bounded backoff after an unexpected close", () => {
    const { client, states } = makeClient();
    client.connect();
    lastSocket().open();

    lastSocket().serverClose(1006);
    expect(client.getState()).toBe("reconnecting");

    vi.advanceTimersByTime(100);
    expect(FakeWebSocket.instances).toHaveLength(2);
    lastSocket().open();
    expect(client.getState()).toBe("connected");
    // A fresh stream id per connection.
    expect(client.getStreamId()).toBe("stream-test-02");
    expect(states).toEqual([
      "connecting",
      "connected",
      "reconnecting",
      "connected",
    ]);
  });

  it("stops after the maximum reconnect attempts", () => {
    const { client } = makeClient();
    client.connect();
    lastSocket().open();

    // maxAttempts = 3 retries; the next failure exhausts them.
    for (let attempt = 0; attempt <= 3; attempt += 1) {
      lastSocket().serverClose();
      vi.advanceTimersByTime(1000);
    }

    expect(client.getState()).toBe("error");
    const socketCount = FakeWebSocket.instances.length;
    vi.advanceTimersByTime(10_000);
    expect(FakeWebSocket.instances).toHaveLength(socketCount);
  });

  it("reconnect() reopens immediately", () => {
    const { client } = makeClient();
    client.connect();
    lastSocket().open();

    client.reconnect();

    expect(FakeWebSocket.instances).toHaveLength(2);
    lastSocket().open();
    expect(client.getState()).toBe("connected");
  });

  it("reports an error when the socket factory throws", () => {
    const { client, states } = makeClient({
      socketFactory: () => {
        throw new Error("no WebSocket here");
      },
    });

    client.connect();

    expect(client.getState()).toBe("error");
    expect(states).toEqual(["connecting", "error"]);
  });
});

describe("messaging and backpressure", () => {
  it("sends only while connected", () => {
    const { client } = makeClient();
    expect(client.send("x")).toBe("not_connected");

    client.connect();
    lastSocket().open();
    expect(client.send("x")).toBe("sent");
    expect(lastSocket().sent).toEqual(["x"]);
  });

  it("drops sends when the socket buffer is full", () => {
    const { client } = makeClient();
    client.connect();
    const socket = lastSocket();
    socket.open();
    socket.bufferedAmount = 1024 * 1024;

    expect(client.send("x")).toBe("dropped");
    expect(socket.sent).toEqual([]);
  });

  it("dispatches validated server messages", () => {
    const { client, messages } = makeClient();
    client.connect();
    lastSocket().open();

    lastSocket().receive(ackFixture);

    expect(messages).toHaveLength(1);
    expect(messages[0]).toMatchObject({ type: "frame_ack", status: "accepted" });
  });

  it("dispatches validated prediction events", () => {
    const { client, messages } = makeClient();
    client.connect();
    lastSocket().open();

    lastSocket().receive({
      schema_version: "1.0",
      type: "sign_prediction",
      stream_id: "stream-demo-0001",
      window_id: 0,
      sequence_start: 0,
      sequence_end: 15,
      status: "recognized",
      gloss_id: "MOCK_GREETING",
      confidence: 0.5,
      model_version: "mock-0",
      latency_ms: 10,
      is_mock: true,
    });

    expect(messages).toHaveLength(1);
    expect(messages[0]).toMatchObject({ type: "sign_prediction", is_mock: true });
  });

  it("dispatches validated caption events including partial translations", () => {
    const { client, messages } = makeClient();
    client.connect();
    lastSocket().open();

    lastSocket().receive({
      schema_version: "1.0",
      type: "caption_update",
      stream_id: "stream-demo-0001",
      window_id: 0,
      gloss_id: null,
      gloss_sequence: ["SYNTH_GREETING", "UNKNOWN"],
      thai_caption: "[ทดสอบ] ทักทาย",
      english_caption: null,
      caption_status: "partial_translation",
      vocabulary_version: "0.0.1-test",
      model_version: "mock-0",
      confidence: 0.5,
      prediction_timestamp_ms: 1000,
      sequence_start: 0,
      sequence_end: 15,
      is_mock: false,
      usage_note: null,
    });

    expect(messages).toHaveLength(1);
    expect(messages[0]).toMatchObject({
      type: "caption_update",
      caption_status: "partial_translation",
      gloss_sequence: ["SYNTH_GREETING", "UNKNOWN"],
    });
  });

  it("surfaces malformed server messages without dropping the connection", () => {
    const { client, messages, invalid } = makeClient();
    client.connect();
    lastSocket().open();

    lastSocket().receive("{not json");
    lastSocket().receive({ type: "frame_ack", status: "bogus" });
    lastSocket().receive({
      schema_version: "1.0",
      type: "caption_update",
      stream_id: "stream-demo-0001",
      window_id: 0,
      gloss_id: "SYNTH_GREETING",
      thai_caption: null,
      english_caption: null,
      caption_status: "caption_ready",
      vocabulary_version: "0.0.1-test",
      model_version: null,
      confidence: null,
      prediction_timestamp_ms: null,
      is_mock: false,
      usage_note: null,
    });

    expect(messages).toEqual([]);
    expect(invalid).toHaveLength(3);
    expect(client.getState()).toBe("connected");
  });
});
