import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import CaptionPanel from "./CaptionPanel";

const PLACEHOLDER = /sign recognition is not configured yet/i;

describe("CaptionPanel", () => {
  it("shows placeholders for Thai and English captions", () => {
    render(<CaptionPanel modelStatus="not_configured" />);

    expect(screen.getByRole("heading", { name: /thai caption/i })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: /english caption/i })).toBeInTheDocument();
    expect(screen.getAllByText(PLACEHOLDER)).toHaveLength(2);
  });

  it("explains that recognition is inactive when no model is configured", () => {
    render(<CaptionPanel modelStatus="not_configured" />);

    expect(screen.getByText(/recognition is not active/i)).toBeInTheDocument();
  });

  it("hides the inactive notice when a model is ready", () => {
    render(<CaptionPanel modelStatus="ready" />);

    expect(screen.queryByText(/recognition is not active/i)).not.toBeInTheDocument();
  });

  it("renders provided captions with correct language attributes", () => {
    render(
      <CaptionPanel
        modelStatus="ready"
        thai="สวัสดี"
        english="Hello"
      />,
    );

    const thai = screen.getByText("สวัสดี");
    const english = screen.getByText("Hello");

    expect(thai).toHaveAttribute("lang", "th");
    expect(english).toHaveAttribute("lang", "en");
    expect(screen.queryByText(PLACEHOLDER)).not.toBeInTheDocument();
  });

  it("does not truncate long Thai captions", () => {
    const longThai = "สวัสดีครับ ".repeat(40).trim();

    render(<CaptionPanel modelStatus="ready" thai={longThai} />);

    expect(screen.getByText(longThai)).toBeInTheDocument();
  });

  it("shows a placeholder for a caption that has not arrived yet", () => {
    render(<CaptionPanel modelStatus="ready" thai="สวัสดี" />);

    expect(screen.getByText("สวัสดี")).toBeInTheDocument();
    expect(screen.getAllByText(PLACEHOLDER)).toHaveLength(1);
  });
});
