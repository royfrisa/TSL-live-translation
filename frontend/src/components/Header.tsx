import ConnectionStatus from "./ConnectionStatus";
import type { BackendConnection, ModelStatus } from "../types/api";

interface HeaderProps {
  connection: BackendConnection;
  modelStatus: ModelStatus;
  appVersion: string;
  /** Version reported by the backend health endpoint, when connected. */
  apiVersion?: string | null;
}

export default function Header({
  connection,
  modelStatus,
  appVersion,
  apiVersion = null,
}: HeaderProps) {
  return (
    <header className="topbar">
      <div className="brand-mark" aria-hidden="true">
        TSL
      </div>
      <div className="brand-text">
        <p className="eyebrow">THAI SIGN LANGUAGE · LIVE CAPTIONS</p>
        <h1>TSL Live Translation</h1>
        <p className="tagline">
          Browser-based Thai Sign Language recognition with bilingual Thai and English
          captions.
        </p>
      </div>
      <div className="header-meta">
        <ConnectionStatus connection={connection} modelStatus={modelStatus} />
        <div className="version-row">
          <span className="version-badge">v{appVersion}</span>
          {apiVersion && <span className="version-badge">API v{apiVersion}</span>}
        </div>
      </div>
    </header>
  );
}
