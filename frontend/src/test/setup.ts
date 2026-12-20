// Registers jest-dom matchers (toBeInTheDocument, toHaveTextContent, ...) with Vitest.
import "@testing-library/jest-dom/vitest";
import { cleanup } from "@testing-library/react";
import { afterEach } from "vitest";

// jsdom does not implement media playback. Camera cleanup calls pause();
// a no-op lets tests exercise our logic without jsdom console noise.
if (typeof HTMLMediaElement !== "undefined") {
  HTMLMediaElement.prototype.pause = () => {};
}

afterEach(() => {
  cleanup();
});
