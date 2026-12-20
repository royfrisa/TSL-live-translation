import CameraPreview from "./components/CameraPreview";

export default function App() {
  return (
    <main className="app-shell">
      <header className="topbar">
        <div className="brand-mark">TSL</div>
        <div>
          <p className="eyebrow">MVP PROTOTYPE</p>
          <h1>Thai Sign Language Live Captions</h1>
        </div>
      </header>

      <section className="intro">
        <p className="eyebrow">BROWSER-FIRST ACCESSIBILITY RESEARCH</p>
        <h2>From live signing to bilingual captions.</h2>
        <p>This starter app currently tests browser camera access. Landmark detection, model inference, and reviewed TSL caption mappings are not yet connected.</p>
      </section>

      <div className="workspace">
        <CameraPreview />
        <section className="panel caption-panel">
          <p className="eyebrow">CAPTION OUTPUT</p>
          <h2>Bilingual captions</h2>
          <div className="caption-box">
            <span>THAI</span>
            <p className="caption-placeholder">Waiting for a validated sign prediction…</p>
          </div>
          <div className="caption-box">
            <span>ENGLISH</span>
            <p className="caption-placeholder">Waiting for a validated sign prediction…</p>
          </div>
          <div className="notice"><strong>Model status:</strong> not configured. No sign is being recognized yet.</div>
        </section>
      </div>

      <footer>
        Prototype only. Do not rely on this app for live interpretation or safety-critical communication.
      </footer>
    </main>
  );
}
