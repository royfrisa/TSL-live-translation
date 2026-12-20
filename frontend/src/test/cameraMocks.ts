/**
 * Reusable mocks for the browser camera APIs.
 *
 * These simulate MediaStream/MediaStreamTrack behaviour (tracks, stop()) so
 * lifecycle and cleanup logic can be tested without physical hardware. Passing
 * them proves nothing about real device compatibility.
 */

import { vi } from "vitest";

export class MockMediaStreamTrack extends EventTarget {
  readonly kind: "video" | "audio";
  readonly deviceId: string;
  readonly label: string;
  readyState: MediaStreamTrackState = "live";
  stop = vi.fn(() => {
    this.readyState = "ended";
  });
  getSettings = vi.fn(
    () => ({ deviceId: this.deviceId }) as MediaTrackSettings,
  );

  constructor(kind: "video" | "audio" = "video", deviceId = "device-1", label = "Mock camera") {
    super();
    this.kind = kind;
    this.deviceId = deviceId;
    this.label = label;
  }
}

export class MockMediaStream {
  private readonly tracks: MockMediaStreamTrack[];

  constructor(tracks: MockMediaStreamTrack[] = [new MockMediaStreamTrack()]) {
    this.tracks = tracks;
  }

  getTracks(): MockMediaStreamTrack[] {
    return this.tracks;
  }

  getVideoTracks(): MockMediaStreamTrack[] {
    return this.tracks.filter((track) => track.kind === "video");
  }

  getAudioTracks(): MockMediaStreamTrack[] {
    return this.tracks.filter((track) => track.kind === "audio");
  }
}

export interface MockStreamOptions {
  deviceId?: string;
  includeAudio?: boolean;
}

export function createMockStream(options: MockStreamOptions = {}): MockMediaStream {
  const { deviceId = "device-1", includeAudio = false } = options;
  const tracks = [new MockMediaStreamTrack("video", deviceId)];
  if (includeAudio) tracks.push(new MockMediaStreamTrack("audio", deviceId, "Mock microphone"));
  return new MockMediaStream(tracks);
}

export function asMediaStream(stream: MockMediaStream): MediaStream {
  return stream as unknown as MediaStream;
}

export interface MockMediaDevices {
  getUserMedia: ReturnType<typeof vi.fn>;
  enumerateDevices: ReturnType<typeof vi.fn>;
  addEventListener: ReturnType<typeof vi.fn>;
  removeEventListener: ReturnType<typeof vi.fn>;
}

let originalMediaDevicesDescriptor: PropertyDescriptor | undefined;

/** Install a controllable navigator.mediaDevices (jsdom has none by default). */
export function stubMediaDevices(overrides: Partial<MockMediaDevices> = {}): MockMediaDevices {
  originalMediaDevicesDescriptor = Object.getOwnPropertyDescriptor(navigator, "mediaDevices");
  const mediaDevices: MockMediaDevices = {
    getUserMedia: vi.fn(async () => asMediaStream(createMockStream())),
    enumerateDevices: vi.fn(async () => []),
    addEventListener: vi.fn(),
    removeEventListener: vi.fn(),
    ...overrides,
  };
  Object.defineProperty(navigator, "mediaDevices", {
    configurable: true,
    value: mediaDevices,
  });
  return mediaDevices;
}

export function restoreMediaDevices(): void {
  if (originalMediaDevicesDescriptor) {
    Object.defineProperty(navigator, "mediaDevices", originalMediaDevicesDescriptor);
  } else {
    Reflect.deleteProperty(navigator, "mediaDevices");
  }
  originalMediaDevicesDescriptor = undefined;
}
