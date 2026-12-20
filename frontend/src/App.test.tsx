import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import App from "./App";

describe("App shell", () => {
  it("renders the application heading", () => {
    render(<App />);
    expect(
      screen.getByRole("heading", { name: /thai sign language live captions/i }),
    ).toBeInTheDocument();
  });

  it("states that sign recognition is not yet configured", () => {
    render(<App />);
    expect(screen.getByText(/not configured/i)).toBeInTheDocument();
  });
});
