import { describe, expect, it } from "vitest";

import { addCaptionToHistory, type CaptionEntry } from "./captionHistory";
import type { CaptionUpdateMessage } from "./messageTypes";

function message(overrides: Partial<CaptionUpdateMessage> = {}): CaptionUpdateMessage {
  return {
    schema_version: "1.0",
    type: "caption_update",
    stream_id: "stream-demo-0001",
    window_id: 1,
    gloss_id: "SYNTH_GREETING",
    thai_caption: "[ทดสอบ] ทักทาย",
    english_caption: "[TEST] greeting",
    caption_status: "caption_ready",
    vocabulary_version: "0.0.1-test",
    model_version: "mock-0",
    confidence: 0.5,
    prediction_timestamp_ms: 1000,
    is_mock: false,
    usage_note: null,
    ...overrides,
  };
}

let idCounter = 0;
function options(now: number) {
  return {
    now,
    nextId: () => `caption-${++idCounter}`,
  };
}

describe("addCaptionToHistory", () => {
  it("adds a new entry with all display fields", () => {
    const history = addCaptionToHistory([], message(), options(1000));

    expect(history).toHaveLength(1);
    expect(history[0]).toMatchObject({
      glossId: "SYNTH_GREETING",
      glossSequence: ["SYNTH_GREETING"],
      thai: "[ทดสอบ] ทักทาย",
      english: "[TEST] greeting",
      status: "caption_ready",
      vocabularyVersion: "0.0.1-test",
      modelVersion: "mock-0",
      confidence: 0.5,
      predictionTimestampMs: 1000,
      sequenceStart: null,
      sequenceEnd: null,
      receivedAt: 1000,
      isMock: false,
      repeatCount: 1,
    });
  });

  it("preserves prediction traceability and sequence metadata", () => {
    const history = addCaptionToHistory(
      [],
      message({
        gloss_id: null,
        gloss_sequence: ["G01", "G02"],
        caption_status: "partial_translation",
        thai_caption: "[ทดสอบ] แรก",
        english_caption: null,
        prediction_timestamp_ms: 1766300000000,
        sequence_start: 10,
        sequence_end: 25,
      }),
      options(1000),
    );

    expect(history[0]).toMatchObject({
      glossId: null,
      glossSequence: ["G01", "G02"],
      status: "partial_translation",
      predictionTimestampMs: 1766300000000,
      sequenceStart: 10,
      sequenceEnd: 25,
      vocabularyVersion: "0.0.1-test",
      modelVersion: "mock-0",
    });
  });

  it("does not suppress across different gloss sequences", () => {
    let history = addCaptionToHistory(
      [],
      message({ gloss_id: "A", gloss_sequence: ["A"] }),
      options(1000),
    );
    history = addCaptionToHistory(
      history,
      message({ gloss_id: "A", gloss_sequence: ["A", "B"] }),
      options(1100),
    );

    expect(history).toHaveLength(2);
  });

  it("keeps the newest entry first", () => {
    let history: CaptionEntry[] = [];
    history = addCaptionToHistory(history, message({ gloss_id: "A" }), options(1000));
    history = addCaptionToHistory(history, message({ gloss_id: "B" }), options(2000));

    expect(history.map((entry) => entry.glossId)).toEqual(["B", "A"]);
  });

  it("suppresses consecutive duplicates inside the window", () => {
    let history = addCaptionToHistory([], message(), options(1000));
    history = addCaptionToHistory(history, message(), options(1500));
    history = addCaptionToHistory(history, message(), options(2000));

    expect(history).toHaveLength(1);
    expect(history[0].repeatCount).toBe(3);
    expect(history[0].receivedAt).toBe(2000);
  });

  it("adds a new entry after the suppression window", () => {
    let history = addCaptionToHistory([], message(), options(1000));
    history = addCaptionToHistory(history, message(), options(9000));

    expect(history).toHaveLength(2);
  });

  it("does not suppress across different statuses or text", () => {
    let history = addCaptionToHistory([], message(), options(1000));
    history = addCaptionToHistory(history, message({ caption_status: "unknown_gloss", thai_caption: null, english_caption: null }), options(1100));
    history = addCaptionToHistory(history, message({ english_caption: "other" }), options(1200));

    expect(history).toHaveLength(3);
  });

  it("bounds the history length", () => {
    let history: CaptionEntry[] = [];
    for (let index = 0; index < 30; index += 1) {
      history = addCaptionToHistory(
        history,
        message({ gloss_id: `G${index}` }),
        { ...options(index * 10_000), limit: 5 },
      );
    }

    expect(history).toHaveLength(5);
    expect(history[0].glossId).toBe("G29");
    expect(history[4].glossId).toBe("G25");
  });

  it("preserves the mock flag and usage note", () => {
    const history = addCaptionToHistory(
      [],
      message({ is_mock: true, usage_note: "context" }),
      options(1000),
    );

    expect(history[0].isMock).toBe(true);
    expect(history[0].usageNote).toBe("context");
  });
});
