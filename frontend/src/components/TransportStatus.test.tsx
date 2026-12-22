import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import TransportStatus from "./TransportStatus";
import { emptyStreamStats, type StreamStats } from "../transport/streamTypes";

const POPULATED: StreamStats = {
  ...emptyStreamStats(),
  framesReceived: 10,
  framesEligible: 8,
  framesSent: 6,
  framesAcknowledged: 5,
  framesDropped: 2,
  framesInvalid: 0,
  lastPayloadBytes: 7200,
  averagePayloadBytes: 7100,
  maxPayloadBytes: 7400,
  lastAckLatencyMs: 12,
  averageAckLatencyMs: 15,
  predictionsReceived: 3,
  lastPredictionStatus: "recognized",
  lastPredictionGloss: "MOCK_GREETING",
};

describe("TransportStatus", () => {
  it("shows the disconnected state with a reconnect action", () => {
    const onReconnect = vi.fn();
    render(
      <TransportStatus
        connectionState="disconnected"
        stats={emptyStreamStats()}
        serverError={null}
        onReconnect={onReconnect}
        onDisconnect={vi.fn()}
      />,
    );

    expect(screen.getByText(/landmark stream: disconnected/i)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /reconnect stream/i }));
    expect(onReconnect).toHaveBeenCalledTimes(1);
    expect(screen.queryByRole("button", { name: /disconnect stream/i })).not.toBeInTheDocument();
  });

  it("shows the connected state with counters and a disconnect action", () => {
    const onDisconnect = vi.fn();
    render(
      <TransportStatus
        connectionState="connected"
        stats={POPULATED}
        serverError={null}
        onReconnect={vi.fn()}
        onDisconnect={onDisconnect}
      />,
    );

    expect(screen.getByText(/landmark stream: connected/i)).toBeInTheDocument();
    expect(screen.getByText(/sent 6 · acknowledged 5 · dropped 2 · predictions 3/i)).toBeInTheDocument();    fireEvent.click(screen.getByRole("button", { name: /disconnect stream/i }));
    expect(onDisconnect).toHaveBeenCalledTimes(1);
  });

  it.each([
    ["connecting", /connecting/i],
    ["reconnecting", /reconnecting/i],
    ["error", /error/i],
  ] as const)("shows the %s state", (state, label) => {
    render(
      <TransportStatus
        connectionState={state}
        stats={emptyStreamStats()}
        serverError={null}
        onReconnect={vi.fn()}
        onDisconnect={vi.fn()}
      />,
    );

    expect(screen.getByText(label)).toBeInTheDocument();
  });

  it("shows a server error message as an alert", () => {
    render(
      <TransportStatus
        connectionState="connected"
        stats={POPULATED}
        serverError="Landmark frame failed validation."
        onReconnect={vi.fn()}
        onDisconnect={vi.fn()}
      />,
    );

    expect(screen.getByRole("alert")).toHaveTextContent(/failed validation/i);
  });
});
