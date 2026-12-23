import type { ModelStatus } from "../types/api";
import type { CaptionEntry } from "../transport/captionHistory";
import StatusMessage from "./StatusMessage";

interface CaptionPanelProps {
  modelStatus: ModelStatus;
  /** Newest-first bounded caption history from the stream hook. */
  history?: readonly CaptionEntry[];
  onClearHistory?: () => void;
  /**
   * Demonstration mode. Mock captions are otherwise hidden: they must never
   * be mistaken for real recognition.
   */
  demoMode?: boolean;
}

const STATUS_TEXT: Record<CaptionEntry["status"], string> = {
  caption_ready: "Reviewed caption",
  unknown_gloss: "Sign not in vocabulary",
  translation_unavailable: "Translation unavailable",
  review_required: "Awaiting review",
};

const STATUS_EXPLANATION: Record<CaptionEntry["status"], string> = {
  caption_ready: "The displayed text comes from the reviewed gloss registry.",
  unknown_gloss: "This sign is not in the reviewed vocabulary yet, so no caption is shown.",
  translation_unavailable: "No reviewed translation is available for this sign.",
  review_required: "The translation for this sign is awaiting linguistic review.",
};

const PLACEHOLDER =
  "Sign recognition is not configured yet. Captions will appear here once a validated model is connected.";
const WAITING_THAI = "Waiting for a reviewed Thai caption…";
const WAITING_ENGLISH = "Waiting for a reviewed English caption…";

function formatTime(timestamp: number): string {
  return new Date(timestamp).toLocaleTimeString([], {
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  });
}

export default function CaptionPanel({
  modelStatus,
  history = [],
  onClearHistory,
  demoMode = false,
}: CaptionPanelProps) {
  const visibleHistory = demoMode ? history : history.filter((entry) => !entry.isMock);
  const latest = visibleHistory[0] ?? null;
  const isReady = latest?.status === "caption_ready";
  const thai = isReady ? latest.thai : null;
  const english = isReady ? latest.english : null;

  return (
    <section className="panel caption-panel" aria-labelledby="caption-panel-heading">
      <div className="panel-heading">
        <div>
          <p className="eyebrow">OUTPUT</p>
          <h2 id="caption-panel-heading">Bilingual captions</h2>
        </div>
        {latest && (
          <span className="status status-active">
            {STATUS_TEXT[latest.status]}
            {latest.isMock ? " (mock)" : ""}
          </span>
        )}
      </div>

      <section className="caption-box" aria-labelledby="thai-caption-heading">
        <h3 id="thai-caption-heading" className="caption-label">
          Thai caption <span className="caption-lang">ไทย</span>
        </h3>
        <div aria-live="polite">
          {thai ? (
            <p className="caption-text caption-thai" lang="th">
              {thai}
            </p>
          ) : (
            <p className="caption-placeholder">{latest ? WAITING_THAI : PLACEHOLDER}</p>
          )}
        </div>
      </section>

      <section className="caption-box" aria-labelledby="english-caption-heading">
        <h3 id="english-caption-heading" className="caption-label">
          English caption
        </h3>
        <div aria-live="polite">
          {english ? (
            <p className="caption-text" lang="en">
              {english}
            </p>
          ) : (
            <p className="caption-placeholder">{latest ? WAITING_ENGLISH : PLACEHOLDER}</p>
          )}
        </div>
      </section>

      {latest?.usageNote && <p className="caption-note">{latest.usageNote}</p>}

      {latest && latest.status !== "caption_ready" && (
        <StatusMessage variant="warning" title={STATUS_TEXT[latest.status]}>
          {STATUS_EXPLANATION[latest.status]}
        </StatusMessage>
      )}

      {modelStatus === "not_configured" && (
        <StatusMessage variant="warning" title="Recognition is not active">
          The backend is connected, but no trained sign-recognition model is configured,
          so no captions are generated yet.
        </StatusMessage>
      )}

      {visibleHistory.length > 0 && (
        <details className="caption-history">
          <summary>Caption history ({visibleHistory.length})</summary>
          <ol className="caption-history-list">
            {visibleHistory.map((entry) => (
              <li key={entry.id} className="caption-history-item">
                <div className="caption-history-meta">
                  <time dateTime={new Date(entry.receivedAt).toISOString()}>
                    {formatTime(entry.receivedAt)}
                  </time>
                  <span>{entry.glossId ?? "unknown gloss"}</span>
                  <span>{STATUS_TEXT[entry.status]}</span>
                  {entry.isMock && <span className="mock-badge">MOCK</span>}
                  {entry.repeatCount > 1 && <span>×{entry.repeatCount}</span>}
                </div>
                {(entry.thai || entry.english) && (
                  <div className="caption-history-text">
                    {entry.thai && <span lang="th">{entry.thai}</span>}
                    {entry.english && <span lang="en">{entry.english}</span>}
                  </div>
                )}
              </li>
            ))}
          </ol>
          {onClearHistory && (
            <button type="button" className="secondary" onClick={onClearHistory}>
              Clear history
            </button>
          )}
        </details>
      )}
    </section>
  );
}
