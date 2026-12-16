# Changelog

## Unreleased — public repository preparation (v0.0.1 baseline)

- Central English TODO based on plan v1.3, retaining all development milestones and partial Mac acceptance.
- English interface, user-facing messages, README, architecture and contributor guidance.
- MIT license approved by the owner; expanded Git exclusions for private/local/generated files.
- No v0.0.2 features, daily automation or changes to original media. Original commit and v0.0.1 tag preserved in the offline Git bundle. The public GitHub history reconstructs the original source snapshot and repository preparation as new commits; the original tag is not recreated automatically.
- Clean-clone fixture generation, 12/12 regression tests, JavaScript and shell syntax passed on Linux; Mac and Final Cut acceptance not repeated.

## v0.0.1 — 2026-12-16

### Implemented
- Local browser single-file inspector (absolute path, synthetic examples or macOS picker).
- Read-only FFprobe container/track inspection: duration, size, resolution, frame rate, timebase, sample rate, channels, time provenance and raw metadata.
- Local startup, dependency/system checks, clear errors, limited request duration and one active request.
- Synthetic fixtures: four camera clips, long DJI-like WAV, simulated screen recording, converted variant, no-audio and broken files, XML fixture; six-hour device-clock difference in manifest and metadata.
- Central TODO v1.2, local Git, no remote or automation at original release.

### Verified
- Linux x86_64, Python 3.12.16, FFprobe 7.1.6: 12/12 unit tests passed.
- Read actual generated media; SHA-256, size and modification time unchanged, including read-only Unicode filename.
- HTTP endpoint, host/origin/token checks and concurrent-request blocking.
- CLI startup on dynamic port and HTTP status; Python compilation, JS and shell syntax.
- Browser smoke test prepared but Chromium executable absent; no visual verification.
- Subsequent partial MacBook acceptance: Python 3.13.1, FFprobe/FFmpeg 8.1.1; startup, synthetic and real MOV inspected. No native picker, MP4, DJI WAV, external drives, Intel iMac or Final Cut acceptance yet.

### Out of scope
SQLite, scanning, relinking, XML exchange, synchronization, proxies, analysis and Cut Replay remain planned. Synthetic XML is not Final Cut validated. Complete Mac acceptance before v0.0.2.
