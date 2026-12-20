import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import StatusMessage from "./StatusMessage";

describe("StatusMessage", () => {
  it("renders an informational message with a polite status role", () => {
    render(
      <StatusMessage variant="info" title="Heads up">
        Something to know.
      </StatusMessage>,
    );

    const message = screen.getByRole("status");
    expect(message).toHaveTextContent("Heads up");
    expect(message).toHaveTextContent("Something to know.");
  });

  it("announces errors assertively with an alert role", () => {
    render(<StatusMessage variant="error">Backend unavailable.</StatusMessage>);

    expect(screen.getByRole("alert")).toHaveTextContent("Backend unavailable.");
  });

  it("renders an optional action", () => {
    render(
      <StatusMessage
        variant="error"
        action={<button type="button">Retry connection</button>}
      >
        Failed.
      </StatusMessage>,
    );

    expect(screen.getByRole("button", { name: /retry connection/i })).toBeInTheDocument();
  });
});
