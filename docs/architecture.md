# Architecture — v0.0.1

Local browser application with a Python standard-library backend rather than a framework, reducing installation requirements on Intel macOS. FFprobe inspects containers and tracks. No generative AI.

```
Browser (HTML/CSS/JS)
  └── JSON API (127.0.0.1)
        ├── Environment: local version and dependency checks
        ├── Native Picker: macOS choose file (user action only)
        └── Media: path validation → FFprobe → structured metadata
```

The browser sends a local path or requests a native picker, not video/audio files. HTTP server and media logic are separate. FFprobe runs without a shell and with a timeout. Allowed containers and the file protocol are restricted. Static access is limited to fixed UI routes. Loopback-only, host/origin/token checks for POST, restrictive Content Security Policy and one active inspection. Not intended to protect against malicious local programs; never expose this server to the network. Originals are never written.

Raw time and timebase values are retained; the UI formats display only. BWF clock fields without timezone remain raw, filesystem timestamps are labeled. No frame/sample timeline model yet.

Future independent modules: SQLite index, identity, matching, sessions, operations, Cut Replay, FCPXML. No placeholder endpoints, databases, native extension or rendering in this version. FastAPI or SwiftUI may be adopted with demonstrated benefit.

Initial environment: Linux x86_64, Python 3.12.16, FFmpeg/FFprobe 7.1.6. Intel Mac support is a goal. MacBook partial acceptance completed; Safari, native picker, Intel iMac and Final Cut integration require validation.
