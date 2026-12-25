import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import CaptionPanel from "./CaptionPanel";
import type { CaptionEntry } from "../transport/captionHistory";

function entry(overrides: Partial<CaptionEntry> = {}): CaptionEntry {
  return {
    id: "caption-1",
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
    receivedAt: 1766300000000,
    isMock: false,
    repeatCount: 1,
    usageNote: null,
    ...overrides,
  };
}

describe("CaptionPanel", () => {
  it("shows placeholders when no caption has arrived", () => {
    render(<CaptionPanel modelStatus="not_configured" />);

    expect(screen.getAllByText(/sign recognition is not configured yet/i)).toHaveLength(2);
  });

  it("renders a reviewed bilingual caption with language attributes", () => {
    render(<CaptionPanel modelStatus="ready" history={[entry()]} />);

    expect(screen.getAllByText("[ทดสอบ] ทักทาย")[0]).toHaveAttribute("lang", "th");
    expect(screen.getAllByText("[TEST] greeting")[0]).toHaveAttribute("lang", "en");
    expect(screen.getAllByText("Reviewed caption").length).toBeGreaterThan(0);
  });

  it("renders the reviewer usage note separately", () => {
    render(
      <CaptionPanel modelStatus="ready" history={[entry({ usageNote: "context note" })]} />,
    );

    expect(screen.getByText("context note")).toBeInTheDocument();
  });

  it("shows an unknown-gloss state without inventing text", () => {
    render(
      <CaptionPanel
        modelStatus="ready"
        history={[entry({ status: "unknown_gloss", thai: null, english: null })]}
      />,
    );

    expect(screen.getAllByText(/sign not in vocabulary/i).length).toBeGreaterThan(0);
    expect(screen.getByText(/waiting for a reviewed thai caption/i)).toBeInTheDocument();
  });

  it("shows a translation-unavailable state", () => {
    render(
      <CaptionPanel
        modelStatus="ready"
        history={[entry({ status: "translation_unavailable", thai: null, english: null })]}
      />,
    );

    expect(screen.getAllByText(/translation unavailable/i).length).toBeGreaterThan(0);
    expect(screen.getByText(/no reviewed translation is available/i)).toBeInTheDocument();
  });

  it("shows a review-required state", () => {
    render(
      <CaptionPanel
        modelStatus="ready"
        history={[entry({ status: "review_required", thai: null, english: null })]}
      />,
    );

    expect(screen.getAllByText(/awaiting review/i).length).toBeGreaterThan(0);
    expect(screen.getByText(/awaiting linguistic review/i)).toBeInTheDocument();
  });

  it("hides mock captions in the normal interface", () => {
    render(<CaptionPanel modelStatus="ready" history={[entry({ isMock: true })]} />);

    expect(screen.queryByText("[ทดสอบ] ทักทาย")).not.toBeInTheDocument();
    expect(screen.queryByText("[TEST] greeting")).not.toBeInTheDocument();
  });

  it("shows mock captions only in the explicitly labelled demo mode", () => {
    render(<CaptionPanel modelStatus="ready" history={[entry({ isMock: true })]} demoMode />);

    expect(screen.getAllByText("[ทดสอบ] ทักทาย").length).toBeGreaterThan(0);
    expect(screen.getAllByText(/\(mock\)/i).length).toBeGreaterThan(0);
  });

  it("lists caption history newest first and clears it", () => {
    const onClear = vi.fn();
    render(
      <CaptionPanel
        modelStatus="ready"
        history={[
          entry({ id: "2", glossId: "NEWEST", glossSequence: ["NEWEST"] }),
          entry({ id: "1", glossId: "OLDEST", glossSequence: ["OLDEST"] }),
        ]}
        onClearHistory={onClear}
        showGlossIds
      />,
    );

    const items = screen.getAllByRole("listitem");
    expect(items).toHaveLength(2);
    expect(items[0]).toHaveTextContent("NEWEST");
    expect(items[1]).toHaveTextContent("OLDEST");
    expect(screen.getByText(/caption history \(2\)/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /clear history/i }));
    expect(onClear).toHaveBeenCalledTimes(1);
  });

  it("hides gloss identifiers from normal history unless debug display is on", () => {
    const { rerender } = render(
      <CaptionPanel modelStatus="ready" history={[entry({ glossId: "SYNTH_GREETING" })]} />,
    );
    expect(screen.queryByText("SYNTH_GREETING")).not.toBeInTheDocument();

    rerender(
      <CaptionPanel
        modelStatus="ready"
        history={[entry({ glossId: "SYNTH_GREETING" })]}
        showGlossIds
      />,
    );
    expect(screen.getByText("SYNTH_GREETING")).toBeInTheDocument();
  });

  it("shows a partial translation with both fields and an explicit warning", () => {
    render(
      <CaptionPanel
        modelStatus="ready"
        history={[
          entry({
            glossId: null,
            glossSequence: ["SYNTH_GREETING", "UNKNOWN"],
            status: "partial_translation",
            thai: "[ทดสอบ] ทักทาย",
            english: "[TEST] greeting",
          }),
        ]}
      />,
    );

    expect(screen.getAllByText(/partial translation/i).length).toBeGreaterThan(0);
    expect(screen.getAllByText("[ทดสอบ] ทักทาย")[0]).toHaveAttribute("lang", "th");
    expect(screen.getAllByText("[TEST] greeting")[0]).toHaveAttribute("lang", "en");
    expect(screen.getByText(/not a complete translation/i)).toBeInTheDocument();
  });

  it("keeps missing language fields explicit in a partial translation", () => {
    render(
      <CaptionPanel
        modelStatus="ready"
        history={[
          entry({
            glossId: null,
            glossSequence: ["SYNTH_GREETING", "UNKNOWN"],
            status: "partial_translation",
            thai: "[ทดสอบ] ทักทาย",
            english: null,
          }),
        ]}
      />,
    );

    expect(screen.getAllByText("[ทดสอบ] ทักทาย")[0]).toHaveAttribute("lang", "th");
    expect(
      screen.getByText(/no reviewed english caption in this partial result/i),
    ).toBeInTheDocument();
  });

  it("shows the repeat count for suppressed duplicates", () => {
    render(<CaptionPanel modelStatus="ready" history={[entry({ repeatCount: 3 })]} />);

    expect(screen.getByText("×3")).toBeInTheDocument();
  });

  it("does not truncate long Thai captions", () => {
    const longThai = "สวัสดีครับ ".repeat(40).trim();
    render(<CaptionPanel modelStatus="ready" history={[entry({ thai: longThai })]} />);

    expect(screen.getAllByText(longThai).length).toBeGreaterThan(0);
  });

  it("keeps the model-not-configured notice", () => {
    render(<CaptionPanel modelStatus="not_configured" />);

    expect(screen.getByText(/recognition is not active/i)).toBeInTheDocument();
  });
});
