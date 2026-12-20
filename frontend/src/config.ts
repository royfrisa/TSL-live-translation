/**
 * Application version, injected at build time from frontend/package.json
 * through Vite's `define` (see frontend/vite.config.ts).
 */

declare const __APP_VERSION__: string;

export const APP_VERSION: string =
  typeof __APP_VERSION__ === "string" ? __APP_VERSION__ : "0.0.0-dev";
