import { describe, expect, it, vi } from "vitest";

import { CameraError } from "./cameraErrors";
import {
  attachStreamToVideo,
  buildVideoConstraints,
  detachStreamFromVideo,
  isCameraSupported,
  listVideoInputDevices,
  requestCameraStream,
  stopStream,
  waitForVideoMetadata,
} from "./cameraService";
import { asMediaStream, createMockStream } from "../test/cameraMocks";

class FakeVideo extends EventTarget {
  srcObject: MediaStream | null = null;
  readyState = 0;
  videoWidth = 320;
  play = vi.fn(async () => {});
  pause = vi.fn();
  removedListeners: string[] = [];

  override removeEventListener(type: string, listener: EventListener, options?: EventListenerOptions | boolean): void {
    this.removedListeners.push(type);
    super.removeEventListener(type, listener, options);
  }
}

function asVideo(video: FakeVideo): HTMLVideoElement {
  return video as unknown as HTMLVideoElement;
}

describe("isCameraSupported", () => {
  it("detects getUserMedia", () => {
    expect(isCameraSupported({ getUserMedia: vi.fn() } as never)).toBe(true);
    expect(isCameraSupported({} as never)).toBe(false);
    expect(isCameraSupported(undefined)).toBe(false);
  });
});

describe("buildVideoConstraints", () => {
  it("defaults to the front camera with flexible ~720p settings and no audio", () => {
    const constraints = buildVideoConstraints();
    const video = constraints.video as MediaTrackConstraints;

    expect(constraints.audio).toBe(false);
    expect(video.facingMode).toEqual({ ideal: "user" });
    expect(video.width).toEqual({ ideal: 1280 });
    expect(video.height).toEqual({ ideal: 720 });
    expect(video.frameRate).toEqual({ ideal: 30, max: 60 });
    expect(video.deviceId).toBeUndefined();
  });

  it("requests an exact device when one is selected", () => {
    const constraints = buildVideoConstraints({ deviceId: "cam-42" });
    const video = constraints.video as MediaTrackConstraints;

    expect(video.deviceId).toEqual({ exact: "cam-42" });
    expect(video.facingMode).toBeUndefined();
  });

  it("supports an environment-facing preference", () => {
    const constraints = buildVideoConstraints({ facingMode: "environment" });

    expect((constraints.video as MediaTrackConstraints).facingMode).toEqual({
      ideal: "environment",
    });
  });
});

describe("requestCameraStream", () => {
  it("forwards constraints to getUserMedia", async () => {
    const getUserMedia = vi.fn(async () => asMediaStream(createMockStream()));
    const constraints = buildVideoConstraints();

    await requestCameraStream(constraints, { getUserMedia } as never);

    expect(getUserMedia).toHaveBeenCalledWith(constraints);
  });

  it("rejects when the API is unavailable", async () => {
    await expect(requestCameraStream({}, undefined as never)).rejects.toMatchObject({
      kind: "unsupported",
    });
  });
});

describe("stopStream", () => {
  it("stops every video and audio track", () => {
    const stream = createMockStream({ includeAudio: true });

    stopStream(asMediaStream(stream));

    expect(stream.getTracks()).toHaveLength(2);
    for (const track of stream.getTracks()) {
      expect(track.stop).toHaveBeenCalledTimes(1);
      expect(track.readyState).toBe("ended");
    }
  });

  it("is safe for null streams", () => {
    expect(() => stopStream(null)).not.toThrow();
    expect(() => stopStream(undefined)).not.toThrow();
  });
});

describe("listVideoInputDevices", () => {
  it("returns video inputs with labels and positional fallbacks", async () => {
    const enumerateDevices = vi.fn(async () => [
      { kind: "videoinput", deviceId: "cam-a", label: "FaceTime HD Camera" },
      { kind: "audioinput", deviceId: "mic", label: "Microphone" },
      { kind: "videoinput", deviceId: "cam-b", label: "" },
    ]);

    await expect(listVideoInputDevices({ enumerateDevices } as never)).resolves.toEqual([
      { deviceId: "cam-a", label: "FaceTime HD Camera" },
      { deviceId: "cam-b", label: "Camera 2" },
    ]);
  });

  it("returns an empty list when enumeration is unsupported", async () => {
    await expect(listVideoInputDevices({} as never)).resolves.toEqual([]);
  });
});

describe("waitForVideoMetadata", () => {
  it("resolves immediately when metadata is already available", async () => {
    const video = new FakeVideo();
    video.readyState = 1;

    await expect(waitForVideoMetadata(asVideo(video))).resolves.toBeUndefined();
  });

  it("resolves when loadedmetadata fires and removes its listeners", async () => {
    const video = new FakeVideo();
    const promise = waitForVideoMetadata(asVideo(video));

    video.dispatchEvent(new Event("loadedmetadata"));

    await expect(promise).resolves.toBeUndefined();
    expect(video.removedListeners).toEqual(expect.arrayContaining(["loadedmetadata", "error"]));
  });

  it("rejects with a playback error when the video element errors", async () => {
    const video = new FakeVideo();
    const promise = waitForVideoMetadata(asVideo(video));

    video.dispatchEvent(new Event("error"));

    await expect(promise).rejects.toMatchObject({ name: "CameraError", kind: "playback" });
  });

  it("rejects when the stream is detached while waiting for metadata", async () => {
    const video = new FakeVideo();
    const promise = waitForVideoMetadata(asVideo(video));

    video.dispatchEvent(new Event("emptied"));

    await expect(promise).rejects.toMatchObject({ kind: "interrupted" });
    expect(video.removedListeners).toEqual(
      expect.arrayContaining(["loadedmetadata", "error", "emptied"]),
    );
  });
});

describe("attachStreamToVideo", () => {
  it("attaches the stream and starts playback", async () => {
    const video = new FakeVideo();
    video.readyState = 1;
    const stream = asMediaStream(createMockStream());

    await attachStreamToVideo(asVideo(video), stream);

    expect(video.srcObject).toBe(stream);
    expect(video.play).toHaveBeenCalledTimes(1);
  });

  it("reports a playback error when play() fails", async () => {
    const video = new FakeVideo();
    video.readyState = 1;
    video.play.mockRejectedValueOnce(new DOMException("blocked", "NotAllowedError"));

    await expect(attachStreamToVideo(asVideo(video), asMediaStream(createMockStream()))).rejects.toMatchObject({
      kind: "playback",
    });
  });
});

describe("detachStreamFromVideo", () => {
  it("pauses and clears srcObject", () => {
    const video = new FakeVideo();
    video.srcObject = asMediaStream(createMockStream());

    detachStreamFromVideo(asVideo(video));

    expect(video.srcObject).toBeNull();
    expect(video.pause).toHaveBeenCalled();
  });

  it("is safe for a missing element", () => {
    expect(() => detachStreamFromVideo(null)).not.toThrow();
  });
});

describe("CameraError", () => {
  it("keeps the kind and message", () => {
    const error = new CameraError("constraints", "unsupported settings");

    expect(error.kind).toBe("constraints");
    expect(error.message).toBe("unsupported settings");
    expect(error.name).toBe("CameraError");
  });
});
