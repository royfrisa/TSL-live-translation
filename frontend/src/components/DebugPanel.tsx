import { useState } from "react";

import type { LandmarkFrame, LandmarkStats, LandmarkSummary } from "../mediapipe/types";
import type { StreamStats } from "../transport/streamTypes";

interface DebugPanelProps {
  summary: LandmarkSummary | null;
  stats: LandmarkStats;
  getLatestFrame: () => LandmarkFrame | null;
  /** Optional transport diagnostics for the landmark stream. */
  transport?: StreamStats;
}

function percent(value: number | null): string {
  return value === null ? "n/a" : `${Math.round(value * 100)}%`;
}

/**
 * Developer-only view: compact summary, measured statistics, and on-demand
 * full-frame JSON (copy button) so the normal UI stays clean.
 */
export default function DebugPanel({ summary, stats, getLatestFrame, transport }: DebugPanelProps) {
  const [copied, setCopied] = useState(false);

  async function copyFrame(): Promise<void> {
    const frame = getLatestFrame();
    if (!frame || !navigator.clipboard) return;
    await navigator.clipboard.writeText(JSON.stringify(frame, null, 2));
    setCopied(true);
  }

  return (
    <section className="panel debug-panel" aria-labelledby="debug-heading">
      <h3 id="debug-heading" className="section-title">
        Developer debug
      </h3>
      <dl className="debug-stats">
        <div>
          <dt>Hand init</dt>
          <dd>{stats.initMs.hand !== undefined ? `${stats.initMs.hand} ms` : "n/a"}</dd>
        </div>
        <div>
          <dt>Pose init</dt>
          <dd>{stats.initMs.pose !== undefined ? `${stats.initMs.pose} ms` : "n/a"}</dd>
        </div>
        <div>
          <dt>Face init</dt>
          <dd>{stats.initMs.face !== undefined ? `${stats.initMs.face} ms` : "n/a"}</dd>
        </div>
        <div>
          <dt>Avg latency</dt>
          <dd>
            {stats.averageLatencyMs === null
              ? "n/a"
              : `${Math.round(stats.averageLatencyMs)} ms`}
          </dd>
        </div>
        <div>
          <dt>Processing</dt>
          <dd>{stats.fps} fps</dd>
        </div>
        <div>
          <dt>Hand detection</dt>
          <dd>{percent(stats.handDetectionRate)}</dd>
        </div>
        <div>
          <dt>Pose detection</dt>
          <dd>{percent(stats.poseDetectionRate)}</dd>
        </div>
        <div>
          <dt>Face detection</dt>
          <dd>{percent(stats.faceDetectionRate)}</dd>
        </div>
        <div>
          <dt>Device</dt>
          <dd className="debug-device">
            {stats.device.platform || "unknown platform"} · {stats.device.userAgent || "unknown UA"}
          </dd>
        </div>
      </dl>

      {transport && (
        <dl className="debug-stats" aria-label="Transport statistics">
          <div>
            <dt>Stream sent / acked</dt>
            <dd>
              {transport.framesSent} / {transport.framesAcknowledged}
            </dd>
          </div>
          <div>
            <dt>Stream dropped / invalid</dt>
            <dd>
              {transport.framesDropped} / {transport.framesInvalid}
            </dd>
          </div>
          <div>
            <dt>Last / avg payload</dt>
            <dd>
              {transport.lastPayloadBytes} B /{" "}
              {transport.averagePayloadBytes === null
                ? "n/a"
                : `${Math.round(transport.averagePayloadBytes)} B`}
            </dd>
          </div>
          <div>
            <dt>Max payload</dt>
            <dd>{transport.maxPayloadBytes} B</dd>
          </div>
          <div>
            <dt>Predictions received</dt>
            <dd>
              {transport.predictionsReceived}
              {transport.lastPredictionStatus
                ? ` (${transport.lastPredictionStatus}${transport.lastPredictionGloss ? `: ${transport.lastPredictionGloss}` : ""})`
                : ""}
            </dd>
          </div>
          <div>
            <dt>Captions received</dt>
            <dd>
              {transport.captionsReceived}
              {transport.lastCaptionStatus
                ? ` (${transport.lastCaptionStatus}${transport.lastCaptionGloss ? `: ${transport.lastCaptionGloss}` : ""})`
                : ""}
            </dd>
          </div>
          <div>
            <dt>Ack latency (last / avg)</dt>
            <dd>
              {transport.lastAckLatencyMs === null
                ? "n/a"
                : `${Math.round(transport.lastAckLatencyMs)} ms`}{" "}
              /{" "}
              {transport.averageAckLatencyMs === null
                ? "n/a"
                : `${Math.round(transport.averageAckLatencyMs)} ms`}
            </dd>
          </div>
        </dl>
      )}

      {summary && (
        <pre className="debug-json" aria-label="Latest landmark summary">
          {JSON.stringify(summary, null, 2)}
        </pre>
      )}

      <button
        type="button"
        className="secondary"
        onClick={() => void copyFrame()}
        disabled={!summary}
      >
        {copied ? "Copied" : "Copy latest frame JSON"}
      </button>
    </section>
  );
}
