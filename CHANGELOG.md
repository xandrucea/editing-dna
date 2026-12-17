# Changelog

## v0.0.3 — 2026-12-17

- Added Projects and recent imports. Read standalone FCPXML and Info.fcpxml in export bundles on request. Show source assets, media representations, timeline items, roles and rational ranges. Unsupported input fails without committing a partial import.
- Added local candidate review with path, stem, duration, frame rate, dimensions and audio evidence. Handle converted files, ambiguous names, disconnected drives, manual search and on-demand duplicate comparison. Explicit links survive restart and can be removed. Source files, XML and Final Cut databases remain untouched.
- Added four tables and a lookup index to existing SQLite v2 catalogs without changing user_version. Imports with identical path and digest reuse the same snapshot.
- Darkened navigation and inspector panels around the white workspace. Added distinct file colors, alternating rows, compact filters, collapsible scan controls and an illustrated README preview.
- Passed 51 Python tests and 13 JavaScript behavior checks on Linux. Playwright smoke coverage now includes project import, search and persistence. Chromium could not launch because its executable was missing. Real Final Cut exports, macOS dialogs, physical drives, codecs and visual layout still need local acceptance.
- No XML export, Final Cut database integration, audio alignment or automated development.

## v0.0.2.3 — 2026-12-17

- Actual local browser media player: the previous release displayed a file-type glyph and loaded only metadata. New capability-scoped read-only HTTP streaming supports MIME, HEAD, full and single-range responses with source identity and fingerprint checks. Explicit loading, ready, playback and error states; XML has no player. Browser codec support varies; no automatic conversion or cache.
- Compact two-line archive rows with path ellipsis/tooltips, vector media/storage icons and OS-reported internal/external location when known. Desktop sticky, independently scrolling inspector; main video/audio metrics and collapsed technical details. Stronger light-theme contrast and persistent error notifications.
- Expandable persistent chronological scan history: per-run source/mode and added/updated/reused counts, older unknowns retained, status, duration and errors; backward-compatible additive SQLite v2 tables and index.
- 40/40 Python tests and 10/10 JS behavior checks passed, including HTTP seeking and actual FFmpeg decode of generated video/audio through the server, source integrity, history/restart and v2 compatibility. Playwright smoke extended; Chromium executable unavailable. Real Mac browser playback, codecs, layout and drive classification remain open.
- No original media modified; no FCPXML import, matching, timeline or development automation.

## v0.0.2.2 — 2026-12-16

- Visible scan mode cards, mode-specific start action and advanced exclusions/confirmations.
- Bottom-right activity notifications with loading, scan progress and completion, queue outcomes, fading success/info, longer warnings and dismissible errors; repeat-action guards and quiet background polling.
- Saved rescan modes and exclusion counts; expandable grouping of possible alternate APFS path histories without modifying the catalog.
- Owner reports availability refresh works; repeated Intenso exFAT smart scan shows 60 reused files and zero errors. Remaining local acceptance is open.
- Linux: 32/32 Python regression tests and 6/6 dependency-free JavaScript behavior checks passed. Browser smoke extended but Chromium executable unavailable; visual Mac acceptance pending.
- No database or media changes, FCPXML import or development automation.

## v0.0.2.1 — 2026-12-16

Stability update after owner-reported archive scan and reconnection issues.

- Transactional SQLite v1→v2 migration with a separate SQLite backup. Proven APFS aliases normalized or merged, with old ID mapping, references and historic scan records retained; conflicting/unverified cases remain separate.
- Filesystem/partition UUID and mount discovery, automatic availability refresh; explicit sample-validated reconnection for weak identities. No automatic merging of different physical drives or ambiguous cloned UUIDs.
- Smart, selected-folder and deep scans, per-source exclusions and explicit root/deep confirmation; excluded files are not treated as missing simply because they were skipped.
- Persistent single-file/retry queue during scanning, bounded FFprobe diagnostics and targeted metadata retry.
- Linux: 32/32 regression tests passed; they cover migration backup and association integrity, conflicting profiles, same-file identity, remounting and weak identity, scan boundaries, queue persistence and retry. Real macOS/NTFS and browser acceptance remain open.
- No original media modified; no FCPXML content import, matching, timeline or daily development automation.

## v0.0.2 — 2026-12-16

### Implemented
- SQLite schema v1 and persistent IDs for volumes, files and scan sources; explicit file addition, recursive scans, metadata reuse by size and modification time, persistent scan results, offline/missing status and manual refresh.
- Single scan worker with progress, pause/resume/cancel at file boundaries; incremental rescan after interruption. XML/FCP packages cataloged without timeline parsing, internal package traversal or media copying.
- Default light UI, optional dark mode, archive list/grid, filters, drive view, right inspector, dedicated test tools. Device profiles support explicit date ranges and signed clock corrections including unknown offsets; raw timestamps unchanged.
- Session membership, media variants, change history, project versions, stable clip IDs and append-only operation log as schema foundations only.
- v0.0.1 remaining Mac acceptance confirmed by owner; specific environment details not supplied.

### Verified
- Linux: 22/22 automated tests passed (including new catalog, volume simulation, metadata, schema and local API tests).
- Python compilation, JavaScript and shell syntax checked. Chromium browser smoke test attempted; system wrapper exists but executable absent. No visual browser acceptance.
- Real NTFS, Mac volume UUIDs, native picker and display require local test. No Final Cut import/export.
- No v0.0.3 or later feature implementation; no automation.

## Public repository preparation (v0.0.1 baseline)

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
