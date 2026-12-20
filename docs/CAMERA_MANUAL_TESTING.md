# Camera Manual Testing Checklist

Automated tests use **mocked** camera APIs (`frontend/src/test/cameraMocks.ts`). They verify lifecycle, cleanup, and error handling logic, but they **cannot** prove compatibility with real cameras, browsers, or devices. Every entry below must be tested by a person on real hardware before it is marked verified.

> **Verification status: none of the devices below have been manually verified yet.** Do not mark a row as passed without an actual test.

## Prerequisites

- The app served from a **secure context**: `http://localhost` / `http://127.0.0.1` or HTTPS.
- A backend is optional for camera testing: the camera must work even when the backend is offline.
- Record the browser version, operating system, and device model for every run.

## Device matrix

| # | Device | Browser | OS | Result (pass/fail/blocked) | Tester | Date | Notes |
|---|---|---|---|---|---|---|---|
| 1 | Laptop/desktop | Chrome | macOS / Windows | not tested | | | |
| 2 | Laptop/desktop | Safari | macOS | not tested | | | |
| 3 | Tablet | Safari | iPadOS | not tested | | | |
| 4 | Phone | Safari | iOS | not tested | | | |
| 5 | Phone | Chrome | Android | not tested | | | |

## Test cases (run per device where applicable)

### Permission
- [ ] Permission is **not** requested on page load; the preview stays off until **Start camera** is clicked.
- [ ] Granting permission starts the preview and the status shows **Camera on**.
- [ ] Denying permission shows the permission-denied message (not a generic error) and a **Retry camera** action.
- [ ] After changing the site permission in browser settings, Retry works without reloading.
- [ ] The browser's permission prompt appears only once per explicit Start/Retry action.

### Preview
- [ ] Live video is displayed, mirrored for the front camera as expected, with no audio playback.
- [ ] The preview keeps a sensible aspect ratio on desktop, tablet, and phone widths.
- [ ] The camera-off placeholder is visible when the camera is stopped.

### Controls and device switching
- [ ] **Stop camera** turns the preview off and the camera indicator (hardware light) turns off.
- [ ] Start → Stop → Start works repeatedly (at least 5 cycles) with no stuck camera.
- [ ] With two cameras available, **Switch camera** changes the feed and the hardware indicator of the old camera turns off.
- [ ] The device selector lists real cameras with readable labels after permission is granted.
- [ ] On a single-camera device, no switch button or selector is shown.

### Lifecycle edge cases
- [ ] Rapidly clicking Start/Stop several times ends in a consistent state (camera off or on, never both).
- [ ] Leaving the tab and returning keeps the preview usable (or shows a clear error with retry).
- [ ] Opening the camera in another app (e.g. video call) and returning shows the camera-unavailable message with retry.
- [ ] Unplugging/disconnecting an external camera shows **Camera disconnected** and stops the stream.
- [ ] Navigating away or closing the tab turns the camera indicator off (no background camera activity).
- [ ] Stopping the backend (if running) does not stop or break the camera preview.

## Recording results

Copy the table above into the team notes (or open a PR updating this file) with actual outcomes. A device may only be marked `pass` after all applicable test cases have been executed on it.
