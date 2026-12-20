import CameraPreview from "./CameraPreview";

/**
 * Camera workspace container: framing guidance around the existing camera
 * preview. Dedicated camera device handling arrives in a later step.
 */
export default function CameraWorkspace() {
  return (
    <section className="workspace-column" aria-labelledby="camera-workspace-heading">
      <div className="section-heading">
        <p className="eyebrow">INPUT</p>
        <h2 id="camera-workspace-heading" className="section-title">
          Camera workspace
        </h2>
        <p className="section-hint">
          Position yourself so your hands and upper body are visible in the frame.
        </p>
      </div>

      <CameraPreview />

      <ul className="framing-tips">
        <li>Keep your hands inside the frame and avoid covering them.</li>
        <li>Use even lighting and face the camera directly.</li>
        <li>Stay about one to two metres from the camera.</li>
      </ul>
    </section>
  );
}
