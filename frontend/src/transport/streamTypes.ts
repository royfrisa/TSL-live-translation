/** Transport-level types: connection state and streaming diagnostics. */

export type ConnectionState =
  | "disconnected"
  | "connecting"
  | "connected"
  | "reconnecting"
  | "error";

export interface StreamStats {
  /** Frames delivered by the landmark loop. */
  framesReceived: number;
  /** Frames with at least one transmitted detection (hand/pose/shared face). */
  framesEligible: number;
  /** Frames successfully handed to the WebSocket. */
  framesSent: number;
  /** Server acknowledgements received (accepted, duplicate or out-of-order). */
  framesAcknowledged: number;
  /** Frames discarded: throttled, backpressured, disconnected, or invalid. */
  framesDropped: number;
  /** Frames that failed contract validation before sending. */
  framesInvalid: number;
  /** Size of the last serialized frame in bytes. */
  lastPayloadBytes: number;
  averagePayloadBytes: number | null;
  maxPayloadBytes: number;
  /** Last measured ack round-trip, in ms. */
  lastAckLatencyMs: number | null;
  averageAckLatencyMs: number | null;
  /** Prediction events received from the server (may be mock). */
  predictionsReceived: number;
  lastPredictionStatus: string | null;
  lastPredictionGloss: string | null;
  /** Caption events received from the server. */
  captionsReceived: number;
  lastCaptionStatus: string | null;
  lastCaptionGloss: string | null;
}

export function emptyStreamStats(): StreamStats {
  return {
    framesReceived: 0,
    framesEligible: 0,
    framesSent: 0,
    framesAcknowledged: 0,
    framesDropped: 0,
    framesInvalid: 0,
    lastPayloadBytes: 0,
    averagePayloadBytes: null,
    maxPayloadBytes: 0,
    lastAckLatencyMs: null,
    averageAckLatencyMs: null,
    predictionsReceived: 0,
    lastPredictionStatus: null,
    lastPredictionGloss: null,
    captionsReceived: 0,
    lastCaptionStatus: null,
    lastCaptionGloss: null,
  };
}

/**
 * Initial transmission cap, independent from the 15 fps MediaPipe processing
 * cap. 10 fps keeps enough temporal detail for sign dynamics while halving
 * network/CPU load; it is provisional and configurable until measured with
 * the ML developer on real devices.
 */
export const DEFAULT_STREAM_MAX_FPS = 10;

/** Bounded number of sent sequences retained for ack latency tracking. */
export const MAX_TRACKED_ACKS = 120;
