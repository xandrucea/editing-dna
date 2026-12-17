# Editing DNA — central project roadmap

**Plan v1.3 · 2026-12-17 · Public English edition · v0.0.3 FCPXML import and local relinking implemented. Mac acceptance pending.**

This consolidated plan replaces v1.0 and the separate Cut Replay v1.1 supplement. Maintain only this TODO as the authoritative development plan.

## 0. Development process

- [x] Inspect the existing repository and code. Public GitHub publication has been authorized by the owner; do not deploy the local application publicly or start daily automation.
- [x] Maintain this file as TODO.md alongside README.md, CHANGELOG.md and docs/architecture.md as needed.
- [ ] Work on only the first open development package per iteration. Document small reproducible changes, tests, acceptance criteria, issues and next steps; check off only completed work. Use Git; never commit original footage, personal paths, credentials, databases or caches.
- [ ] Verify the actual target environment. Cloud tests cannot replace Mac and Final Cut tests. If local access is unavailable, supply code and local test instructions; leave untested criteria open.
- [ ] Use moderate reasoning for limited modules, high for FCPXML, synchronization, deterministic editing and native integration; extra high only when justified. No runtime AI API where mathematical methods suffice.

## 1. Product goals and milestones

**v0.1.0 — usable project preparation:** catalog local drives/folders, find video, DJI microphone and screen recordings, propose matches, confirm relationships, assemble projects and export editable FCPXML to Final Cut. Screen recordings are synchronized automatically or manually depending on evidence. Final Cut initially handles proxies when needed. v0.0.1 is only the first step, not the entire MVP.

**v0.2 — technical editing assistance and Cut Replay:** analyze recordings, propose trims, removals, splits and speed adjustments; record every step, replay visibly, pause, review and correct. Include a feedback archive from the first replay release. Export reviewed states to Final Cut.

**v0.3–0.4 — media identity, optional proxies and personal editing profile:** recognize conversions, review old edits and feedback, collect persistent references.

**v0.5–1.0 — own editor:** multitrack timeline, manual tools, playback/rendering, optional AI and deeper Final Cut integration. Final Cut remains the finishing tool initially; full replacement is not a prerequisite.

## 2. Architecture and media protection

- Local macOS application: initially localhost browser UI and Python backend (e.g. FastAPI), SQLite. Separate core logic, UI and Final Cut bridge to enable future SwiftUI/native app. No public server required; bind to 127.0.0.1 by default. Validate inputs/paths, parse XML without external entities.
- FFmpeg/ffprobe for metadata, decoding, audio and optional proxies; NumPy/SciPy for audio comparison; OpenCV for motion. Evaluate Audalign rather than assuming it works.
- Support Intel Macs (including older iMacs running macOS Sequoia) and external drives (read-only NTFS, ExFAT); verify actual environment, Python/FFmpeg availability, free space and Final Cut version.
- Read originals only. Never rename, delete, move or overwrite metadata; never directly modify Final Cut libraries. Write only to selected work/cache folders. Reference files instead of unnecessary copies; no video copies per project/operation.
- Persist and version indexes and analyses, incremental updates, CPU/worker limits, progress, pause at safe boundaries, cancellation, resume and error list. No full decoding of all archival media on first scan.
- Data model: Volume, File Instance, Logical Recording, Media Variant, Tracks, Media Relationship/Offset, Session, Project/Clip, Analysis, Operation, Project Version, Feedback and Export. Audio matching is a relationship, not shared file identity. Track time provenance and timezone status; do not invent unknown times. Rational frame/sample-accurate times; separate source and timeline time.
- Log nondestructive edit operations (v0.0.2/0.0.6). FCPXML for interchange; do not assume public live timeline editing API. Distinguish navigation from editing.

## 3. Development towards first release

### v0.0.1 — Local startup and test material

- [x] Minimal local startup, dependency checks, installation instructions and simple UI. No full archive management or AI.
- [x] Record macOS/Final Cut version, XML version if available, Mac architecture, DJI model and typical formats, or document local verification steps.
- [x] Prepare small test set: 3–5 videos with camera audio, 1–2 DJI WAVs (one long recording covering multiple clips), screen recording, converted video and old FCPXML. Include filename collisions, missing audio and time offset. Real footage stays local; synthetic fixtures allowed.
- [x] Document failures and expected results in test manifest; select files, read and display media information.
- **Acceptance:** local startup, selectable fixtures, correct data, installation and tests documented; leave local Mac acceptance open unless actually verified.
- [x] **Remaining Mac acceptance:** owner confirmed successful completion on 2026-12-16 before v0.0.2. Exact macOS/Final Cut versions and DJI model were not provided; keep these environment details open. This is owner-reported, not a cloud test.
- **Evidence 2026-12-16:** code, startup, test manifest, synthetic fixtures created; 12/12 Linux tests passed, JS/shell syntax checked. Chromium browser test blocked by missing binary. Final Cut not tested. No later modules started. See CHANGELOG.md.
- **Partial MacBook acceptance 2026-12-16:** Python 3.13.1, FFprobe/FFmpeg 8.1.1; browser launches, synthetic MOV and a real MOV read successfully. Personal files are not retained in archive yet (expected). Native picker, DJI WAV, MP4, external drives and Intel iMac not explicitly confirmed.

### v0.0.2 — Media index, drives and Cut Replay foundations

- [x] Light theme by default, optional dark mode, subtle mint accents, visible version. Left navigation (Archive, Matches, Drives, later Projects and Tools), central media list/grid, collapsible right inspector. Mark unimplemented areas; timeline later.
- [x] Explicitly add selected files to persistent archive; visible after restart, fixtures separate. List/grid and search. No media copies.
- [x] Flexible schema: Sessions and Memberships as independent entities with stable IDs, roles, source ranges, individual offsets, status, provenance, manual locks and change history. Many-to-many, not exclusive groups; distinguish variants/backups from synchronized sources. No automatic matching or drag-and-drop yet.
- [x] Recursively scan user-selected folders/volumes for video, audio, screen recording candidates, XML/FCPXML/FCPXMLD and Final Cut backups. Catalog .fcpbundle as packages; inspect internal media only with approval; avoid caches and symlink loops.
- [x] ffprobe metadata: path, name, size, format, duration, resolution, orientation, frame rate, tracks, times and available timecode.
- [x] Volume identity (UUID or documented fallback), path, online/offline and scan time; distinguish same-named drives. Manual scanning; future opt-in detection of attached drives. Keep offline records and update incrementally.
- [x] Archive search/filters by type, date, drive and availability; show required offline drive.
- [x] Device profiles with corrections per device/time period: suspected DJI six-hour shift, unknown direction. Keep raw/corrected time separately; distinguish daylight saving, UTC and device clock.
- [x] Cut Replay foundation: schema for immutable operation log, initial state, project versions and stable clip/operation IDs. No replay UI yet.
- **Acceptance:** 22 automated Linux tests passed, including SQLite schema initialization/version guard, persistent IDs, simulated same-name drive identities, disconnect/reconnect, re-mount with UUID, incremental probe reuse, package boundaries, source integrity, many-to-many relationships and immutable operations. Browser smoke test prepared but Chromium executable unavailable.
- **Owner-reported v0.0.2 acceptance:** large archive scan, file addition after scanning, restart persistence, package cataloging and offline display worked. Reconnection failed to update status, macOS alternate-path duplicates and metadata errors were observed; single-file addition was blocked during scans. Addressed in the following stability package. Real NTFS and complete UI acceptance remain open.
- **Implementation notes:** one scan worker; per-file commits; pause/cancel at file boundaries, restart interrupted scans by rescanning with metadata reuse. Date filter uses filesystem modification date (UTC), not presumed recording time. XML/package discovery only. Device corrections are explicitly assigned, not inferred. No matching, drag-and-drop, timeline or replay UI. See CHANGELOG.md.

### v0.0.2.1 — Media archive stability

- [x] Normalize verified macOS APFS Data-volume alternate paths; avoid merging distinct drives or conversions based on names or similar metadata.
- [x] Back up v1 database before migrating to v2. Merge only stat-proven live aliases with matching indexed size/mtime; retain old file IDs as aliases, preserve relationships, source files and historic scan records. Conflicts and unverified aliases remain separate.
- [x] Restore known volume identity by filesystem or partition UUID, including a changed mount location; reject ambiguous cloned UUIDs. Weak identity repair requires explicit user confirmation and matching sample paths/size/mtime.
- [x] Automatic background availability checks (approximately every 15 seconds when idle) without scanning drive contents; manual refresh remains.
- [x] Smart scan (default), selected-folder and deep modes, per-source exclusion paths, explicit whole-volume and deep-scan confirmation. All modes preserve symlink, cache, FCP package and device boundaries.
- [x] Persist explicit file additions and metadata retries requested during a running scan in a local queue; process after scan with identity verification.
- [x] Show bounded FFprobe diagnostics and retry individual failed metadata reads without deleting entries.
- [x] 32/32 automated Linux regression tests for migration, preserved relationships/conflicts, same-file proof, simulated reconnection, partition UUID parsing, queue persistence, scan scopes and retry.
- [ ] **Local acceptance:** stop v0.0.2, update without deleting SQLite, confirm local pre-v2 backup, verify observed duplicate pairs and archive counts; reconnect the previously problematic drive and check automatic/manual status without rescan. Test read-only NTFS, queue, scan options and retry. Review any unresolved aliases. Real macOS and browser behavior not yet verified by the assistant.
- **Scope:** no FCPXML parsing, audio matching, drag-and-drop or Cut Replay execution in this stability release. Historical scan sources may remain visible as alias history.

- **Owner follow-up:** automatic media availability refresh works; Intenso (exFAT) displayed online with UUID identity. Screenshot of a repeated smart scan shows 60 reused files and zero errors. Full archive alias verification, read-only NTFS, queued addition and metadata retry remain open. The mode selector was too hidden and actions lacked clear feedback.

### v0.0.2.2 — Interaction and usability

- [x] Always-visible scan mode cards with descriptions and a mode-specific action label; advanced exclusions and required confirmations remain available.
- [x] Non-blocking bottom-right notifications for manual operations, loading, errors, scan progress/completion and queued work. Success/info dismiss after four seconds; warnings after nine; errors stay until dismissed (bounded recent history). No routine polling notifications.
- [x] In-flight action guards, spinner/busy feedback, and disabled scan starts during active scans; preserve file-add queue access.
- [x] Drive source rows show saved scan mode and exclusion count; visually group possible APFS alternate path history on the same volume, retaining both individual paths and scan results. No catalog changes or inferred media merges.
- [x] Python regressions and dependency-free JavaScript behavior tests; optional browser smoke test extended.
- [ ] **Local acceptance:** verify visible modes, scan and refresh feedback, fade/dismiss, guarded repeat clicks, queue completion, drive history expansion and responsive layout in Safari/Chrome. Browser executable unavailable in test environment; local visual verification required.
- **Scope:** UI only; no new DB migration, media matching, FCPXML parsing or automation.

- **Owner follow-up:** persistent error messages are confirmed useful. Selection displayed a play-like media-type icon but metadata only; requested compact list, stronger contrast, visible inspector and scan history.

### v0.0.2.3 — Archive refinement and media playback

- [x] Diagnose previous issue: no player or media endpoint existed (not a verified codec failure). Add read-only video/audio preview, explicit controls and states; token-authorized expiring URLs, MIME and HTTP single-range support. Verify source identity and size/mtime before serving, reject stale/replaced files, no XML player. No automatic transcoding or cache.
- [x] Sticky, independently scrolling desktop Inspector; compact primary resolution/fps/size/duration (audio-specific values), collapsible file, technical, timestamps, profile, storage and raw metadata; selection/preview race guards.
- [x] Denser two-line archive rows, ellipsized path with full path tooltip, distinctive vector type and storage icons. Internal/external reported by diskutil; unavailable/unknown explicit. No image cataloging.
- [x] Expandable chronological sidebar history with pagination and persistent per-run added/updated/reused, errors, mode, source and status; preserve unknown historical values. Additive backward-compatible SQLite v2 extension (no version bump).
- [x] Darker text and clearer sidebar/inspector contrast; retain feedback and manually dismissed errors.
- [x] 40 Python tests and 10 JS behavior checks pass; FFmpeg decoded synthetic video and audio over actual HTTP, including seek. Browser smoke test extended but Chromium executable unavailable.
- [ ] **Local acceptance:** real browser playback and codec compatibility, sticky inspector, compact layout, offline media, scan history, real drive classification and remaining 0.0.2.1/0.0.2.2 acceptance.
- **Scope:** no automatic preview conversion, image cataloging, FCPXML parsing, audio matching, Cut Replay execution or development automation.

### v0.0.3 — FCPXML import and relinking

- [x] Read-only import of old FCPXML/XML packages: assets, timelines, start/end, roles and relevant metadata; handle XML versions explicitly.
- [x] Catalog old .fcpbundle and backups; initially export XML from a copy in Final Cut; no direct proprietary database editing.
- [x] Find sources using original path, basename, duration, frame rate and other metadata. Consider converted MOV/MP4; never match by name alone.
- [x] Hash on demand for byte-identical duplicates; expand fingerprints later. XML alone without original/proxy/reference cannot establish identity visually.
- [x] Status: confirmed, likely, ambiguous, offline, missing. Manually confirm uncertain matches; never overwrite old XML.
- [x] Add an illustrated README preview with synthetic data. Darken both side panes, separate file types by shape and color, and allow compact browsing with scan controls folded.
- [x] Verify synthetic FCPXML 1.8 and 1.11, duplicate names, MOV/MP4, offline and modified media, reversible links, import persistence and API checks. 51 Python and 13 JS tests passed.
- [ ] **Local acceptance on Intel macOS:** verify native XML/bundle picker, real exports with roles and timing, media on a reconnected drive, player and pane layout. Browser automation could not launch here. Earlier hardware checks remain open.
- **Acceptance:** import an old project, find moved file, do not auto-match incorrect same-name file, show offline source.

### v0.0.4 — DJI audio matching and synchronization

- [ ] Treat automatic matches as suggestions; persist manual accept/reject/correct/lock. Later scans must not overwrite locked relationships. Recheck offset after changes; preserve old values.
- [ ] Decode camera audio/DJI WAV into common comparison format (mono/reduced rate), keep originals untouched.
- [ ] Find candidates by time overlap including possible ±6h device shift; widen/skip time filter if conversion metadata unreliable.
- [ ] Audio fingerprint candidates; cross-correlation or comparable technique for precise offset. Score is heuristic, not established probability.
- [ ] Support multiple short videos per long WAV, multiple DJI files per video, segmented recordings, transmitters and channels. Derive clock correction from several unambiguous matches.
- [ ] Measure drift for long recordings, warn/provide manual correction above tolerance; no resampling originals. Handle missing camera audio, music, microphone differences, weak/ambiguous signals; no forced assignments.
- [ ] Results list with audio preview, offset, accept/reject and persistence. Cache fingerprints and analyze only relevant files.
- **Acceptance:** match multiple videos to long WAV despite six-hour shift and transcoding with intact audio; test signal/listening. Target residual offset at most one frame on suitable short clips; document difficult/long cases.

### v0.0.5 — Screen recordings and sessions

- [ ] Visual bundle management: drag/drop individual media between sessions and unassigned media, either move membership or add link; distinguish actions. Manually create, merge, split sessions; provide non-drag alternative.
- [ ] Reuse long DJI media across sessions with individual source ranges/offsets; never physically move or duplicate. Mark changed relationships for sync review and recalculation.
- [ ] Undo/redo manual assignments, log changes, respect confirmed locks. Test move, additional link, undo, restart and unchanged originals.
- [ ] Classify screen recording candidates from metadata/names, permit manual labeling; resolution alone insufficient.
- [ ] Group video, audio and screen recording by overlap, folder, device, audio match or manual selection. Common audio/timecode for sync; otherwise coarse suggestions and manual offset using a reference event.
- [ ] Visualize overlaps and gaps. Time-aligned sources in separate tracks rather than concatenation.
- **Acceptance:** camera + DJI + screen recording session, separate secure and uncertain matches; persistent manual sync.

### v0.0.6 — Project assembly and operation history

- [ ] Projects on left; choose or drag sessions/files into projects. Separate archive relationships and project selection; reuse sessions without copies. Timeline bottom, inspector right.
- [ ] Project name, format, frame rate and source selection; separate archive/project. Suggestions by date/folder/session/search, select/deselect individual or batch, reorder and manual in/out.
- [ ] Offer original and converted variants, preferred quality; smaller conversion not automatically compatible proxy. Use confirmed DJI, retain separate camera audio (optional mute), screen recording separate source.
- [ ] Simple session/timeline preview with correct alignment and missing-media warnings.
- [ ] Typed operations: synchronize, assign, split, trim, remove, move, retime, change audio. Store order, timestamp, media ID, source range, before/after timeline positions, parameters, rationale, analysis/algorithm version, measurements, status, dependencies.
- [ ] Deterministic reconstruction, checkpoints as needed, handle retiming/ripple. Accept/reject/correct as new decisions; recompute dependent operations or mark conflicts.
- **Acceptance:** save/reopen multi-session project, switch sources, reconstruct at least five operations both directions, identical result after restart, no extra video copies.

### v0.0.7 — FCPXML export and Final Cut import

- [ ] Generate small valid XML referencing local source and manually import. Determine compatible FCPXML version from local exports and validate DTD.
- [ ] Event, project, sequence and references; encoded file URLs, stable UUIDs, exact time/source start/frame rate/audio roles. DJI sync-clip or connected audio following real import test; screen connected video, multicam later.
- [ ] User chooses session order. New project, no overwriting; reference instead of render. Report missing sources, permit offline export only explicitly. Save XML; later optional documented handoff to Final Cut; test storage/import behavior.
- [ ] Export selected project state as versioned FCPXML with stable operation markers. Removed source ranges remain traceable. Test compatible FCPXML time mapping for retiming and AV sync.
- [ ] Roundtrip: export XML from Final Cut, compare relevant times, sources, roles and sync.
- **Acceptance:** two states imported as separate projects and playable in installed Final Cut version, correct video/DJI/screen sync and no unnoticed missing media. Syntax alone insufficient.

### v0.0.8 — Proxy workflow, bridge test and release

- [ ] Per-project proxy choice: none or Final Cut generates after import. Test Transcode Media/proxy storage, quality, switching and original-based output in Final Cut. Normally keep DJI WAV intact. No whole-archive transcode.
- [ ] Prepare reduced decode resolution for later analysis without requiring permanent proxies.
- [ ] Separate feasibility test for native macOS Workflow Extension: identify active project, read/set playhead, localhost communication. Not MVP requirement. Navigation is not live timeline editing; document results.
- [ ] End-to-end scan to real Final Cut project; fix issues, docs, database backup, repeatable install, measure CPU/storage.
- [ ] Release v0.1.0 only after MVP criteria met; document limitations.

## 4. Beyond MVP

### v0.2 — Technical analysis and Editing DNA – Cut Replay

#### 4.1 Technical analysis without generative AI

- [ ] Motion Analyzer per clip: global movement, rotation and sudden direction changes via optical flow/feature tracking and robust transform fit; optionally evaluate FFmpeg vidstabdetect. Distinguish intentional pans from shake; flag uncertainty. Sufficient temporal sampling despite reduced spatial decode.
- [ ] Local subject movement after camera compensation, stillness, low activity, long pauses with adjustable thresholds; do not label still footage automatically bad.
- [ ] Sharpness (Laplacian variance), brightness, black frames, scene changes, audio level/speech pauses. Separate measurements and creative judgments.
- [ ] Version persisted measurements, timeline visualization, adjust thresholds without re-decoding; user overrides. Test FCPXML favorites/rejects, keywords, markers and selected ranges; generate rough cut.

#### 4.2 Cut Replay — observable, reproducible editing

- [ ] Generate automatic proposals as operations (trim, split, remove, speed change, move, etc.); store measurement and rationale per operation. Generative AI not required.
- [ ] Minimal multitrack timeline with clip blocks, audio, markers, playhead and current step.
- [ ] Replay stored operations: play/pause, step forward/back, start/end, scrubber, 0.25×–4× replay speed independent of clip speed. No analysis rerun.
- [ ] Modes: automatic, guided observation, wait for approval each step, replay previously recorded sequence.
- [ ] Before/after preview per operation, play affected source range, show rationale and duration change. Progress, safe pause and cancel for lengthy analysis/rendering.
- [ ] Accept/reject/adjust; consistently recompute downstream operations or display conflicts. Export reviewed version via FCPXML.
- **Acceptance:** analyze, trim, split, speed up test clip; pause, reverse, replay at multiple speeds without reanalysis; compare reconstructed and saved state. Record successes and false positives on real clips.

#### 4.3 Error archive and feedback (from v0.2)
- [ ] Mark problem during replay: capture operation, source range, timeline position, thresholds, algorithm version and rationale.
- [ ] Optional local before/after frames or short excerpts; comment and desired behavior (e.g. intentional pan); reference existing media, no unsolicited copies.
- [ ] Filter cases by category, algorithm version and project; export compact Markdown/JSON package with optional frames for targeted review and tool improvement.
- [ ] Use confirmed cases as regression tests; check threshold/algorithm changes against old cases. No automatic training or data transfer.
- **Acceptance:** flag deliberately bad edit, document, correct and reproduce in test.

#### 4.4 Synchronized Final Cut review (after bridge feasibility)
- [ ] Extend small Swift-based Workflow Extension, bidirectional playhead sync, verify project/version. Next replay step shows matching position in open matching project; warn on mismatch.
- [ ] Show removed sections in original/before preview in Editing DNA. Export final or selected intermediate version via FCPXML; no unsolicited new projects each step.
- [ ] Evaluate accessibility-based live control separately and optionally, if requested; not prerequisite, never on originals.
- **Limit:** animated state changes initially occur in Editing DNA; Final Cut shows corresponding position and imported states. No promise of live cuts/retimes in open Final Cut timeline. Native bridge requires practical testing.

### v0.3 — Robust media identity and optional proxies
- [ ] Expand audio/visual fingerprints for originals, converted versions and copies on other drives. Distinguish temporal coverage, crop, speed and trimmed versions; do not blindly transfer analysis. No reliable content match without reference.
- [ ] Only after benefit assessment, own FFmpeg proxy generation: ProRes Proxy/H.264, selectable resolution, cache/storage limits, cancel, integrity check, no overwrites.
- [ ] FCPXML media-rep for originals/proxies, stable asset ID; check timebase/frame rate/duration/orientation/audio; real import/relink tests. Relink missing originals when compatible.
- [ ] Delete proxies only after explicit confirmation and only self-generated cache files; never originals or conversions used as originals.
- **Acceptance:** compatible original/proxy switching and relinking; detect damaged/incompatible proxies.

### v0.4 — Editing DNA: learn from previous films
- [ ] Catalog/compare old XML projects and backups of same film; evaluate actual scene selection with raw media, only editing structure without sources.
- [ ] Cut lengths, transitions, speed, audio roles, overlaps, recurring structures; style profiles per film type/period. Compare used/unused ranges to technical analysis; do not infer creative intent from correlations.
- [ ] Store Cut Replay corrections and revised Final Cut XML as feedback/references; expand error archive and regression tests; no model training required.
- **Acceptance:** compare several fully linked reference projects meaningfully; expose gaps and reproduce feedback.

### v0.5 — Simple standalone editing interface
- [ ] Decide native/browser after playback tests. Synchronized multitrack preview, playhead, zoom, trim, split, move, undo/redo, audio selection, project persistence; nondestructive timeline and exact timebase.
- [ ] Integrate technical suggestions/replay; switch camera/screen sources. Optional multicam, drift correction, shortcuts, proxy playback and basic original-based FFmpeg output.
- [ ] Continue FCPXML support. Decide effects, titles, color correction and professional rendering independently.

### v0.6+ — Optional AI and advanced integration
- [ ] Evaluate local speech recognition, semantic search and image/content classification only with tangible benefit; measure cost/hardware.
- [ ] Optional AI chat for creative rough cuts with style references and manual approval; data transfer only after explicit consent, no own model training assumed.
- [ ] MCP/further native integration only after stable features and FCPXML roundtrip. Develop toward v1.0 based on real workflows.

## 5. Open decisions and risks
- [ ] Confirm DJI model, direction/consistency of six-hour shift using real files, screen audio/timecode. No guaranteed synchronization without common reference.
- [ ] Determine XML version and old backup types; manual XML export if required. Check conversions for date, audio, timebase and frame rate.
- [ ] Decide cache/project storage and permissions; NTFS read-only. Measure index/audio matching performance on Intel Mac, set limits.
- [ ] Confirm missing originals, multiple copies and filename collisions; finalize UI and repository setup. License: MIT approved by owner.
- [ ] Test Final Cut playhead bridge and real FCPXML import on Mac; no guaranteed live timeline manipulation.

## 6. Technical references (verify documentation before implementation)
- [Apple FCPXML](https://developer.apple.com/documentation/professional-video-applications/fcpxml-reference)
- [Creating FCPXML Documents](https://developer.apple.com/documentation/professional-video-applications/creating-fcpxml-documents)
- [Content and metadata exchange](https://developer.apple.com/documentation/professional-video-applications/content-and-metadata-exchanges-with-final-cut-pro)
- [sync-clip](https://developer.apple.com/documentation/professional-video-applications/sync-clip)
- [media-rep](https://developer.apple.com/documentation/professional-video-applications/media-rep)
- [asset](https://developer.apple.com/documentation/professional-video-applications/asset)
- [Final Cut Pro user guide](https://support.apple.com/guide/final-cut-pro/welcome/mac)
- [FFmpeg](https://ffmpeg.org/documentation.html)
- [OpenCV](https://docs.opencv.org/)
- [SciPy](https://docs.scipy.org/doc/scipy/)
- [Audalign (candidate)](https://github.com/benfmiller/audalign)

## 7. Prompt for next iteration

> Use plan v1.3 and the current GitHub code v0.0.3. Review outstanding local acceptance before starting v0.0.4. Work on DJI audio matching and synchronization only, starting with a small testable step. Preserve all original media, import snapshots and local decisions. Keep suggestions reviewable and reversible. Maintain TODO, README, CHANGELOG and Git. Document actual tests and pending Mac checks. No daily automation.
