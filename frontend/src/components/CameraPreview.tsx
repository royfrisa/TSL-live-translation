import { useEffect, useRef, useState } from "react";

type CameraState = "stopped" | "starting" | "running" | "error";

export default function CameraPreview() {
  const videoRef = useRef<HTMLVideoElement>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const [cameraState, setCameraState] = useState<CameraState>("stopped");
  const [message, setMessage] = useState("Camera is off. Start the camera to begin.");

  async function startCamera() {
    if (!navigator.mediaDevices?.getUserMedia) {
      setCameraState("error");
      setMessage("Camera access is unavailable. Use a supported browser and a secure context (localhost or HTTPS).");
      return;
    }

    setCameraState("starting");
    setMessage("Waiting for camera permission…");
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: false,
        video: { facingMode: "user", width: { ideal: 1280 }, height: { ideal: 720 } },
      });
      streamRef.current = stream;
      if (videoRef.current) {
        videoRef.current.srcObject = stream;
        await videoRef.current.play();
      }
      setCameraState("running");
      setMessage("Camera is running locally in this browser. Landmark extraction is the next development step.");
    } catch (error) {
      const reason = error instanceof Error ? error.message : "Unknown camera error";
      setCameraState("error");
      setMessage(`Could not start the camera: ${reason}`);
    }
  }

  function stopCamera() {
    streamRef.current?.getTracks().forEach((track) => track.stop());
    streamRef.current = null;
    if (videoRef.current) videoRef.current.srcObject = null;
    setCameraState("stopped");
    setMessage("Camera stopped.");
  }

  useEffect(() => () => {
    streamRef.current?.getTracks().forEach((track) => track.stop());
  }, []);

  return (
    <section className="panel camera-panel">
      <div className="panel-heading">
        <div>
          <p className="eyebrow">CAMERA INPUT</p>
          <h2>Live camera preview</h2>
        </div>
        <span className={`status status-${cameraState}`}>{cameraState}</span>
      </div>
      <div className="video-frame">
        <video ref={videoRef} autoPlay muted playsInline aria-label="Camera preview" />
        {cameraState !== "running" && <div className="video-placeholder">Camera preview will appear here</div>}
      </div>
      <div className="camera-actions">
        <button onClick={startCamera} disabled={cameraState === "starting" || cameraState === "running"}>Start camera</button>
        <button className="secondary" onClick={stopCamera} disabled={cameraState === "stopped"}>Stop camera</button>
      </div>
      <p className="helper-text" role="status">{message}</p>
    </section>
  );
}
