import StatusMessage from "./StatusMessage";
import type { ModelStatus } from "../types/api";

interface CaptionPanelProps {
  /** Latest validated Thai caption. Null until a prediction arrives. */
  thai?: string | null;
  /** Latest validated English caption. Null until a prediction arrives. */
  english?: string | null;
  modelStatus: ModelStatus;
}

const PLACEHOLDER =
  "Sign recognition is not configured yet. Captions will appear here once a validated model is connected.";

/**
 * Bilingual caption output. The props are already shaped for future prediction
 * events; nothing is invented while no model is configured.
 */
export default function CaptionPanel({
  thai = null,
  english = null,
  modelStatus,
}: CaptionPanelProps) {
  return (
    <section className="panel caption-panel" aria-labelledby="caption-panel-heading">
      <div className="panel-heading">
        <div>
          <p className="eyebrow">OUTPUT</p>
          <h2 id="caption-panel-heading">Bilingual captions</h2>
        </div>
      </div>

      <section className="caption-box" aria-labelledby="thai-caption-heading">
        <h3 id="thai-caption-heading" className="caption-label">
          Thai caption <span className="caption-lang">ไทย</span>
        </h3>
        {thai ? (
          <p className="caption-text caption-thai" lang="th">
            {thai}
          </p>
        ) : (
          <p className="caption-placeholder">{PLACEHOLDER}</p>
        )}
      </section>

      <section className="caption-box" aria-labelledby="english-caption-heading">
        <h3 id="english-caption-heading" className="caption-label">
          English caption
        </h3>
        {english ? (
          <p className="caption-text" lang="en">
            {english}
          </p>
        ) : (
          <p className="caption-placeholder">{PLACEHOLDER}</p>
        )}
      </section>

      {modelStatus === "not_configured" && (
        <StatusMessage variant="warning" title="Recognition is not active">
          The backend is connected, but no trained sign-recognition model is configured,
          so no captions are generated yet.
        </StatusMessage>
      )}
    </section>
  );
}
