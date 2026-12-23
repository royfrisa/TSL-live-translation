import { useCallback, useState } from "react";

import CameraWorkspace from "./components/CameraWorkspace";
import CaptionPanel from "./components/CaptionPanel";
import Header from "./components/Header";
import StatusMessage from "./components/StatusMessage";
import { APP_VERSION } from "./config";
import { useBackendHealth } from "./hooks/useBackendHealth";
import { addCaptionToHistory, type CaptionEntry } from "./transport/captionHistory";
import type { CaptionUpdateMessage } from "./transport/messageTypes";
import type { HealthCheckErrorKind } from "./types/api";

/** User-facing explanations. Raw errors are never shown in the UI. */
const BACKEND_ERROR_MESSAGES: Record<HealthCheckErrorKind, string> = {
  network:
    "Cannot reach the backend service. Make sure it is running and that the API URL is correct.",
  timeout: "The backend did not respond in time. It may be busy or unreachable.",
  http_error: "The backend responded with an unexpected HTTP error.",
  invalid_response: "The backend sent a response the app could not understand.",
  aborted: "The request was cancelled.",
  configuration:
    "The frontend API configuration is invalid. Check VITE_API_BASE_URL in your .env file.",
};

export default function App() {
  const { connection, health, errorKind, modelStatus, isChecking, retry } =
    useBackendHealth();
  const [captions, setCaptions] = useState<CaptionEntry[]>([]);

  const handleCaption = useCallback((message: CaptionUpdateMessage) => {
    setCaptions((history) => addCaptionToHistory(history, message));
  }, []);
  const clearCaptions = useCallback(() => setCaptions([]), []);

  return (
    <div className="app-shell">
      <Header
        connection={connection}
        modelStatus={modelStatus}
        appVersion={APP_VERSION}
        apiVersion={health?.version ?? null}
      />

      <main className="app-main">
        {connection === "unavailable" && errorKind && (
          <StatusMessage
            variant="error"
            title="Backend unavailable"
            action={
              <button
                type="button"
                className="secondary"
                onClick={retry}
                disabled={isChecking}
              >
                Retry connection
              </button>
            }
          >
            {BACKEND_ERROR_MESSAGES[errorKind]}
          </StatusMessage>
        )}

        <div className="workspace">
          <CameraWorkspace onCaption={handleCaption} />
          <CaptionPanel
            modelStatus={modelStatus}
            history={captions}
            onClearHistory={clearCaptions}
          />
        </div>
      </main>

      <footer className="app-footer">
        Prototype only. Sign recognition is not yet functional. Do not rely on this app
        for live interpretation or safety-critical communication.
      </footer>
    </div>
  );
}
