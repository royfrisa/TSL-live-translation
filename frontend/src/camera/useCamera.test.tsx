import { act, renderHook, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import {
  attachStreamToVideo,
  isCameraSupported,
  listVideoInputDevices,
  requestCameraStream,
} from "./cameraService";
import { CameraError } from "./cameraErrors";
import { useCamera } from "./useCamera";
import { asMediaStream, createMockStream } from "../test/cameraMocks";

vi.mock("./cameraService", async (importOriginal) => {
  const actual = await importOriginal<typeof import("./cameraService")>();
  return {
    ...actual,
    isCameraSupported: vi.fn(() => true),
    requestCameraStream: vi.fn(),
    attachStreamToVideo: vi.fn(),
    listVideoInputDevices: vi.fn(),
  };
});

const mockIsSupported = vi.mocked(isCameraSupported);
const mockRequest = vi.mocked(requestCameraStream);
const mockAttach = vi.mocked(attachStreamToVideo);
const mockListDevices = vi.mocked(listVideoInputDevices);

const DEVICES = [
  { deviceId: "cam-a", label: "Front camera" },
  { deviceId: "cam-b", label: "Back camera" },
];

function setup() {
  const video = document.createElement("video");
  const videoRef = { current: video };
  const hook = renderHook(() => useCamera(videoRef));
  return { video, ...hook };
}

beforeEach(() => {
  vi.resetAllMocks();
  mockIsSupported.mockReturnValue(true);
  mockListDevices.mockResolvedValue(DEVICES);
  mockAttach.mockImplementation(async (video, stream) => {
    video.srcObject = stream;
  });
});

describe("useCamera", () => {
  it("starts idle without requesting anything", () => {
    const { result } = setup();

    expect(result.current.state).toEqual({ status: "idle" });
    expect(mockRequest).not.toHaveBeenCalled();
  });

  it("initializes the camera successfully", async () => {
    const stream = createMockStream({ deviceId: "cam-a" });
    mockRequest.mockResolvedValueOnce(asMediaStream(stream));

    const { result, video } = setup();
    await act(async () => {
      await result.current.start();
    });

    expect(result.current.state).toEqual({ status: "active", deviceId: "cam-a" });
    expect(result.current.selectedDeviceId).toBe("cam-a");
    expect(result.current.devices).toEqual(DEVICES);
    expect(video.srcObject).toBe(asMediaStream(stream));
    expect(mockRequest).toHaveBeenCalledWith(
      expect.objectContaining({
        audio: false,
        video: expect.objectContaining({ facingMode: { ideal: "user" } }),
      }),
    );
  });

  it("reports permission denial distinctly", async () => {
    mockRequest.mockRejectedValueOnce(new DOMException("denied", "NotAllowedError"));

    const { result } = setup();
    await act(async () => {
      await result.current.start();
    });

    expect(result.current.state).toEqual({ status: "error", error: "permission_denied" });
  });

  it("reports a missing camera", async () => {
    mockRequest.mockRejectedValueOnce(new DOMException("none", "NotFoundError"));

    const { result } = setup();
    await act(async () => {
      await result.current.start();
    });

    expect(result.current.state).toEqual({ status: "error", error: "no_camera" });
  });

  it("reports an unsupported browser without requesting a stream", async () => {
    mockIsSupported.mockReturnValueOnce(false);

    const { result } = setup();
    await act(async () => {
      await result.current.start();
    });

    expect(result.current.state).toEqual({ status: "error", error: "unsupported" });
    expect(mockRequest).not.toHaveBeenCalled();
  });

  it("reports a camera that is already in use", async () => {
    mockRequest.mockRejectedValueOnce(new DOMException("busy", "NotReadableError"));

    const { result } = setup();
    await act(async () => {
      await result.current.start();
    });

    expect(result.current.state).toEqual({ status: "error", error: "camera_in_use" });
  });

  it("reports unsupported constraints", async () => {
    mockRequest.mockRejectedValueOnce(new DOMException("bad", "OverconstrainedError"));

    const { result } = setup();
    await act(async () => {
      await result.current.start();
    });

    expect(result.current.state).toEqual({ status: "error", error: "constraints" });
  });

  it("reports playback failure and releases the stream", async () => {
    const stream = createMockStream();
    mockRequest.mockResolvedValueOnce(asMediaStream(stream));
    mockAttach.mockRejectedValueOnce(new CameraError("playback", "preview failed"));

    const { result } = setup();
    await act(async () => {
      await result.current.start();
    });

    expect(result.current.state).toEqual({ status: "error", error: "playback" });
    expect(stream.getTracks()[0].stop).toHaveBeenCalled();
  });

  it("stop releases every track and clears the video element", async () => {
    const stream = createMockStream({ includeAudio: true });
    mockRequest.mockResolvedValueOnce(asMediaStream(stream));

    const { result, video } = setup();
    await act(async () => {
      await result.current.start();
    });

    act(() => {
      result.current.stop();
    });

    expect(result.current.state).toEqual({ status: "idle" });
    for (const track of stream.getTracks()) {
      expect(track.stop).toHaveBeenCalled();
    }
    expect(video.srcObject).toBeNull();
  });

  it("switching devices stops the previous stream", async () => {
    const first = createMockStream({ deviceId: "cam-a" });
    const second = createMockStream({ deviceId: "cam-b" });
    mockRequest
      .mockResolvedValueOnce(asMediaStream(first))
      .mockResolvedValueOnce(asMediaStream(second));

    const { result } = setup();
    await act(async () => {
      await result.current.start();
    });
    await act(async () => {
      await result.current.selectDevice("cam-b");
    });

    expect(first.getTracks()[0].stop).toHaveBeenCalled();
    expect(result.current.state).toEqual({ status: "active", deviceId: "cam-b" });
    expect(mockRequest).toHaveBeenLastCalledWith(
      expect.objectContaining({
        video: expect.objectContaining({ deviceId: { exact: "cam-b" } }),
      }),
    );
  });

  it("cycles to the next device with switchCamera", async () => {
    const first = createMockStream({ deviceId: "cam-a" });
    const second = createMockStream({ deviceId: "cam-b" });
    mockRequest
      .mockResolvedValueOnce(asMediaStream(first))
      .mockResolvedValueOnce(asMediaStream(second));

    const { result } = setup();
    await act(async () => {
      await result.current.start();
    });
    await act(async () => {
      await result.current.switchCamera();
    });

    expect(result.current.state).toEqual({ status: "active", deviceId: "cam-b" });
  });

  it("handles an unexpected device disconnection", async () => {
    const stream = createMockStream();
    mockRequest.mockResolvedValueOnce(asMediaStream(stream));

    const { result } = setup();
    await act(async () => {
      await result.current.start();
    });

    act(() => {
      stream.getVideoTracks()[0].dispatchEvent(new Event("ended"));
    });

    expect(result.current.state).toEqual({ status: "error", error: "device_lost" });
    expect(stream.getTracks()[0].stop).toHaveBeenCalled();
  });

  it("does not let a pending request overwrite stop", async () => {
    let resolveRequest!: (stream: MediaStream) => void;
    mockRequest.mockImplementationOnce(
      () =>
        new Promise<MediaStream>((resolve) => {
          resolveRequest = resolve;
        }),
    );

    const { result } = setup();
    let startPromise!: Promise<void>;
    act(() => {
      startPromise = result.current.start();
    });
    expect(result.current.state).toEqual({ status: "requesting_permission" });

    act(() => {
      result.current.stop();
    });
    expect(result.current.state).toEqual({ status: "idle" });

    const late = createMockStream();
    await act(async () => {
      resolveRequest(asMediaStream(late));
      await startPromise;
    });

    expect(late.getTracks()[0].stop).toHaveBeenCalled();
    expect(result.current.state).toEqual({ status: "idle" });
  });

  it("does not let an older request overwrite a newer selection", async () => {
    const first = createMockStream({ deviceId: "cam-a" });
    const second = createMockStream({ deviceId: "cam-b" });
    let resolveFirst!: (stream: MediaStream) => void;
    mockRequest
      .mockImplementationOnce(
        () =>
          new Promise<MediaStream>((resolve) => {
            resolveFirst = resolve;
          }),
      )
      .mockResolvedValueOnce(asMediaStream(second));

    const { result } = setup();
    act(() => {
      void result.current.start();
    });
    await act(async () => {
      await result.current.selectDevice("cam-b");
    });
    expect(result.current.state).toEqual({ status: "active", deviceId: "cam-b" });

    await act(async () => {
      resolveFirst(asMediaStream(first));
      await Promise.resolve();
    });

    expect(first.getTracks()[0].stop).toHaveBeenCalled();
    expect(result.current.state).toEqual({ status: "active", deviceId: "cam-b" });
  });

  it("retries after a failure", async () => {
    const stream = createMockStream({ deviceId: "cam-a" });
    mockRequest
      .mockRejectedValueOnce(new DOMException("busy", "NotReadableError"))
      .mockResolvedValueOnce(asMediaStream(stream));

    const { result } = setup();
    await act(async () => {
      await result.current.start();
    });
    expect(result.current.state).toEqual({ status: "error", error: "camera_in_use" });

    await act(async () => {
      await result.current.retry();
    });
    expect(result.current.state).toEqual({ status: "active", deviceId: "cam-a" });
  });

  it("releases a stream that is still attaching when the user stops", async () => {
    const stream = createMockStream();
    mockRequest.mockResolvedValueOnce(asMediaStream(stream));
    let resolveAttach!: () => void;
    mockAttach.mockImplementationOnce((video, mediaStream) => {
      video.srcObject = mediaStream;
      return new Promise<void>((resolve) => {
        resolveAttach = resolve;
      });
    });

    const { result, video } = setup();
    act(() => {
      void result.current.start();
    });
    await waitFor(() => expect(mockAttach).toHaveBeenCalled());

    act(() => {
      result.current.stop();
    });

    expect(stream.getTracks()[0].stop).toHaveBeenCalled();
    expect(video.srcObject).toBeNull();
    expect(result.current.state).toEqual({ status: "idle" });

    await act(async () => {
      resolveAttach();
    });
    expect(result.current.state).toEqual({ status: "idle" });
  });

  it("releases the camera on unmount", async () => {
    const stream = createMockStream();
    mockRequest.mockResolvedValueOnce(asMediaStream(stream));

    const { result, video, unmount } = setup();
    await act(async () => {
      await result.current.start();
    });

    unmount();

    expect(stream.getTracks()[0].stop).toHaveBeenCalled();
    expect(video.srcObject).toBeNull();
  });
});
