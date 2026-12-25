/**
 * Caption integration: validated server JSON -> bounded history -> UI.
 * Uses synthetic fixture text only; no real TSL translation is represented.
 */

import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import CaptionPanel from "../components/CaptionPanel";
import { addCaptionToHistory } from "./captionHistory";
import { parseServerMessage } from "./messageValidation";
import type { CaptionUpdateMessage } from "./messageTypes";

const base = {
  schema_version: "1.0",
  type: "caption_update",
  stream_id: "stream-demo-0001",
  window_id: 0,
  gloss_id: "SYNTH_GREETING",
  gloss_sequence: ["SYNTH_GREETING"],
  thai_caption: "[ทดสอบ] ทักทาย",
  english_caption: "[TEST] greeting",
  caption_status: "caption_ready",
  vocabulary_version: "0.0.1-test",
  model_version: "mock-0",
  confidence: 0.5,
  prediction_timestamp_ms: 1000,
  sequence_start: 0,
  sequence_end: 15,
  is_mock: false,
  usage_note: null,
};

function parseCaption(raw: string): CaptionUpdateMessage | null {
  const message = parseServerMessage(raw);
  return message?.type === "caption_update" ? message : null;
}

describe("caption pipeline integration", () => {
  it("renders a validated complete caption in separate Thai/English fields", () => {
    const message = parseCaption(JSON.stringify(base));
    expect(message).not.toBeNull();
    const history = addCaptionToHistory([], message!, { now: 1000 });
    render(<CaptionPanel modelStatus="ready" history={history} />);

    expect(screen.getAllByText("[ทดสอบ] ทักทาย")[0]).toHaveAttribute("lang", "th");
    expect(screen.getAllByText("[TEST] greeting")[0]).toHaveAttribute("lang", "en");
    expect(screen.getAllByText("Reviewed caption").length).toBeGreaterThan(0);
  });

  it("renders a validated partial translation with an explicit warning", () => {
    const message = parseCaption(
      JSON.stringify({
        ...base,
        gloss_id: null,
        gloss_sequence: ["SYNTH_GREETING", "UNKNOWN"],
        english_caption: null,
        caption_status: "partial_translation",
      }),
    );
    expect(message).not.toBeNull();
    const history = addCaptionToHistory([], message!, { now: 1000 });
    render(<CaptionPanel modelStatus="ready" history={history} />);

    expect(screen.getAllByText("[ทดสอบ] ทักทาย")[0]).toHaveAttribute("lang", "th");
    expect(screen.getAllByText("Partial translation").length).toBeGreaterThan(0);
    expect(screen.getByText(/not a complete translation/i)).toBeInTheDocument();
  });

  it("renders unavailable and unknown states without inventing caption text", () => {
    for (const status of ["translation_unavailable", "unknown_gloss"] as const) {
      const message = parseCaption(
        JSON.stringify({
          ...base,
          thai_caption: null,
          english_caption: null,
          caption_status: status,
        }),
      );
      expect(message).not.toBeNull();
      const history = addCaptionToHistory([], message!, { now: 1000 });
      const { unmount } = render(<CaptionPanel modelStatus="ready" history={history} />);
      expect(screen.queryByText("[ทดสอบ] ทักทาย")).not.toBeInTheDocument();
      expect(screen.queryByText("[TEST] greeting")).not.toBeInTheDocument();
      unmount();
    }
  });

  it("ignores malformed caption events and suppresses repeated captions", () => {
    expect(
      parseCaption(
        JSON.stringify({ ...base, caption_status: "caption_ready", english_caption: null }),
      ),
    ).toBeNull();

    const message = parseCaption(JSON.stringify(base));
    expect(message).not.toBeNull();
    let history = addCaptionToHistory([], message!, { now: 1000 });
    history = addCaptionToHistory(history, message!, { now: 1200 });
    expect(history).toHaveLength(1);
    expect(history[0].repeatCount).toBe(2);
  });
});
