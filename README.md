# Editing DNA

**A local-first toolkit for finding, preparing and eventually editing footage — with every decision traceable.**

Editing DNA is an early-stage macOS-oriented project for filmmakers who work with scattered archives, camera footage, external microphones and screen recordings. It aims to turn raw media into editable projects for Final Cut Pro without changing the source files.

**Current version: v0.0.1 · Media Inspector.** This is a working foundation, not yet an automatic editor.

## What works today

- Inspect a single local video or audio file with FFprobe.
- View duration, dimensions, format, video/audio tracks, frame rate and raw timestamps with provenance.
- Choose a file by path or native macOS file picker.
- Explore reproducible synthetic test recordings, including filename collisions and a six-hour microphone clock offset.
- Run locally with Python's standard library — no account, cloud upload or AI API.

## Roadmap

| Milestone | Planned capabilities |
| --- | --- |
| 0.0.2 | Persistent media catalog, external drives, light UI, flexible media relationships |
| 0.0.3–0.0.5 | FCPXML import/relinking, DJI audio matching, screen recordings and sessions |
| 0.0.6–0.1.0 | Project assembly, operation history, FCPXML export and proxy workflow |
| 0.2 | Motion/stillness analysis, Cut Replay and feedback archive |
| 0.3–0.4 | Media identity, optional proxies, learning from prior edits |
| 0.5+ | Standalone editing interface and optional AI |

### Cut Replay — planned

A recorded sequence of nondestructive editing operations: observe, pause, step forward or backward, review a proposed cut and correct it. Replay speed is independent of footage speed. Reviewed states can eventually be exported to Final Cut Pro; direct live timeline editing is not promised.

See [TODO.md](TODO.md) for the complete, authoritative development plan and acceptance criteria.

## Installation

Requirements: a Mac with Python 3.9+ and FFprobe. FFmpeg is needed to generate synthetic fixtures. Intel compatibility is a design goal; native acceptance is still incomplete. On macOS with [Homebrew](https://brew.sh/), install missing dependencies:

```sh
brew install python ffmpeg
```

Clone and run:

```sh
git clone https://github.com/xandrucea/editing-dna.git
cd editing-dna
python3 scripts/generate_fixtures.py
bash start.command
```

Open http://127.0.0.1:8765 if the browser does not open automatically. If that port is in use, run `bash start.command --port 8766`. Stop with Ctrl+C in Terminal. Closing the browser alone does not stop the server. No Python packages are needed for runtime. If Finder blocks the startup script, use the Terminal command; do not disable macOS security.

Fixture generation is optional for inspecting your own files. It requires FFmpeg with libx264, AAC and PCM, and refuses to overwrite an existing fixtures directory.

## Quick acceptance test

- Select the synthetic camera MOV: 3 seconds, 480 × 270, 25 fps, video and audio.
- Select the DJI-like WAV: 18 seconds, mono 48 kHz; its clock is six hours ahead of the simulated camera device. Matching is not implemented.
- Inspect the simulated screen recording (640 × 360), converted MP4 (320 × 180), same-name different video, silent video and deliberately broken file.
- A failed inspection leaves the previous successful result visible; XML import is not implemented.
- Select your own file via the picker or paste its absolute path (Finder: Option+Command+C). Try MOV, MP4, DJI WAV and an external drive; safely eject a test drive and verify the missing-path error.
- Check environment with `python3 -m editing_dna.environment`. Record macOS, architecture, tool versions, available storage, Final Cut version and DJI model locally. For XML version, inspect an export from a disposable Final Cut test project.

The MacBook partial acceptance confirmed startup, synthetic MOV and one real MOV. Native picker, MP4, DJI WAV, external drives, Intel iMac and Final Cut remain unverified.

## Tests

```sh
python3 scripts/generate_fixtures.py  # only when fixtures/ is absent
python3 -m unittest discover -s tests -v
```

The test suite covers metadata, missing/broken files, filename collisions, Unicode paths, read-only media integrity and local API safeguards. Generated fixtures are ignored by Git; the XML fixture is synthetic and not validated in Final Cut. Optional browser smoke test: `scripts/smoke_browser.py` (requires Playwright and Chromium).

## Data and privacy

No database in v0.0.1. Information is displayed temporarily; media is not uploaded, copied, rendered or transcoded by the inspector. The OS may update access times during reads. The application binds only to localhost, not a network interface. Never expose the local HTTP server publicly.

Original footage, personal paths, caches, exports, databases and generated fixtures must stay out of Git. Use synthetic reproductions for issues and tests.

## Project structure

- `editing_dna/media.py` — read-only media inspection
- `editing_dna/environment.py` — environment and dependency checks
- `editing_dna/server.py` — local HTTP API
- `editing_dna/static/` — browser interface
- `scripts/` and `tests/` — synthetic fixtures and regression tests
- [Architecture](docs/architecture.md) · [Roadmap](TODO.md) · [Changelog](CHANGELOG.md) · [Contributing](CONTRIBUTING.md)

## License

MIT. See [LICENSE](LICENSE). Editing DNA is an independent project, not affiliated with Apple or DJI.
