import { defineConfig } from "vitest/config";
import react from "@vitejs/plugin-react";
import packageJson from "./package.json";

export default defineConfig({
  plugins: [react()],
  // Read Vite environment variables (VITE_*) from the repository root .env file
  // so frontend and backend share a single .env.example template.
  envDir: "..",
  define: {
    // Exposed through src/config.ts; keeps the UI version in sync with package.json.
    __APP_VERSION__: JSON.stringify(packageJson.version),
  },
  server: { host: "127.0.0.1", port: 5173, strictPort: true },
  test: {
    environment: "jsdom",
    setupFiles: ["./src/test/setup.ts"],
    include: ["src/**/*.test.{ts,tsx}"],
  },
});
