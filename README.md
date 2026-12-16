# Editing DNA

**A local-first toolkit for finding, preparing and eventually editing footage — with every decision traceable.**

Editing DNA is a macOS-oriented project for filmmakers who work with scattered archives, camera footage, external microphones and screen recordings. It aims to turn raw media into editable projects for Final Cut Pro without changing the source files.

**Current version: v0.0.2.3 · Archive refinement and media playback.** Media management is working; matching and automatic editing are not yet implemented.

## What works today

- Inspect video/audio files locally using FFprobe and play browser-supported formats with native media controls, seeking and explicit playback status.
- Explicitly add files or recursively scan chosen folders and drives. Metadata is persisted in SQLite without copying media.
- Reuse previously inspected files when size and modification time are unchanged.
- Track known drives, offline entries and scan sources. Filter by type, drive, availability, modified date, metadata state and search.
- Catalog FCPXML/XML, FCPXMLD and Final Cut library/backup packages without opening their internal media or importing timelines.
- Light theme (default), optional dark mode, dense list/grid views, sticky compact inspector with collapsible details, separate synthetic test media. Storage/type icons distinguish known internal/external drives, unavailable and unknown locations.
- Expandable chronological scan history with persistent per-run mode, counts and source location for new runs.
- Manual device time profiles with date ranges and an unknown offset option; show corrected times separately from originals.
- Database foundations for flexible session memberships, variants and Cut Replay operation history; no matching, editing or replay UI yet.

## Roadmap

| Milestone | Capabilities |
| --- | --- |
| 0.0.1 | Local media inspector |
| 0.0.2 | Persistent catalog, external drives, light UI, flexible relationship schema |
| 0.0.2.1 | Safe archive migration, drive reconnection, scan modes, queue, diagnostics |
| 0.0.2.2 | Visible scan modes, action feedback, grouped scan history |
| 0.0.2.3 | Read-only media playback, compact archive/inspector, persistent scan history |
| 0.0.3–0.0.5 | FCPXML import/relinking, DJI audio matching, screen recordings and sessions |
| 0.0.6–0.1.0 | Project assembly, operation history, FCPXML export and proxy workflow |
| 0.2 | Motion/stillness analysis, Cut Replay and feedback archive |
| 0.3–0.4 | Media identity, optional proxies, learning from prior edits |
| 0.5+ | Standalone editing interface and optional AI |

### Cut Replay — planned

A recorded sequence of nondestructive editing operations: observe, pause, step forward or backward, review a proposed cut and correct it. Replay speed is independent of footage speed. Reviewed states can eventually be exported to Final Cut Pro; direct live timeline editing is not promised.

See [TODO.md](TODO.md) for the complete, authoritative development plan and acceptance criteria.

## Installation & update

Requirements: a Mac with Python 3.9+ and FFprobe. FFmpeg is needed to generate synthetic fixtures. On macOS with [Homebrew](https://brew.sh/), install missing dependencies:

```sh
brew install python ffmpeg
git clone https://github.com/xandrucea/editing-dna.git
cd editing-dna
python3 scripts/generate_fixtures.py
bash start.command
```

Fixture generation is optional and refuses to overwrite an existing fixtures directory. It requires FFmpeg with libx264, AAC and PCM. Open http://127.0.0.1:8765 if the browser does not open automatically. If that port is in use, run `bash start.command --port 8766`. Stop with Ctrl+C in Terminal. No Python packages are needed for runtime. If Finder blocks the startup script, use the Terminal command; do not disable macOS security.

For future updates, stop the server, run `git pull --ff-only` from the cloned folder, then `bash start.command`. No build step is required.

## Using the archive

1. **Archive → Choose file** (macOS), or paste an absolute path and click **Add file**. A file only enters the archive after explicit addition. During a scan, it is queued locally and processed after the scan; recent queue results are visible.
2. **Choose folder** opens the macOS picker, or use the path field to scan a chosen folder or drive. Scan a small folder first. Cancel or pause at a file boundary; completed entries remain stored. A new scan after interruption reuses unchanged metadata. A scan still walks directory entries. Choose one of the visible scan mode cards: Smart scan skips common system/application folders; Selected folder permits a broader walk within the chosen folder; Deep scan includes private/hidden directories only after confirmation. All modes still skip known caches, symlinks, package contents, app data and other mounted devices. Open **Exclusions & confirmations**. Enter excluded subfolders one per line, relative to the selected root. Whole-volume scans require explicit confirmation.
3. Search, switch between List/Grid, choose a drive or type, filter metadata errors, or filter by file modification dates (UTC, not recording time). A screen-recording candidate is based on name, not confirmed content.
4. Select an entry to see its metadata in the right inspector. Cataloged XML and packages have no imported timeline or track metadata. Select an error row to see a specific FFprobe diagnostic, then **Retry metadata** (queued if a scan is running).
5. Under **Drives**, availability refreshes automatically (usually within 15–20 seconds when idle), or click **Refresh availability**. Known filesystem/partition UUIDs reconnect even at a new mount path without reindexing. A weaker fallback (mount path/device/inode/birth time) cannot prove identity across every reconnect. If the signature changes, select the mounted root in **Reconnect drive** and confirm it is the same physical drive; up to 12 existing sample paths and their size/mtime must match. Never use a backup/copy for this operation. If the drive already has a separate catalog, the application refuses to merge it. Ambiguous identities remain offline. Missing status is based on complete source scans, not live per-file monitoring.
6. **Device profiles**: add a profile, optional validity dates, a correction in hours (positive adds time; negative subtracts), and the known clock basis. Leave offset blank if unknown. Assign the profile to an archive file using the inspector. Original and corrected timestamps are separate. BWF date/time may be combined as an explicitly derived timestamp, without guessing timezone. DST/timezone conversions are not inferred.
7. **Tools → Media inspector** still reads individual source files without adding them. Use synthetic samples for demonstrations; they are excluded from the personal archive.

## Data and privacy

Database location on macOS:
```
~/Library/Application Support/Editing DNA/catalog.sqlite3
```

On Linux the database defaults to `$XDG_DATA_HOME/editing-dna/catalog.sqlite3` (or `~/.local/share/editing-dna/catalog.sqlite3`). To use a dedicated test database, specify `bash start.command --database /absolute/path/to/test-data/catalog.sqlite3`. Use a dedicated database directory, not an archive folder. Stop the application before copying/backing up the database. Do not commit or upload it; it contains private file paths and metadata.

**Updating from v0.0.2:** stop the old server first. On first startup, schema v1 is backed up using SQLite's backup API to `catalog.sqlite3.before-v2` (numbered suffix if the filename exists), then migrated to v2. Keep the backup private and do not delete the existing database. Proven live APFS aliases are normalized/merged without decoding media; old IDs and relationship references are preserved, and historical sources may remain as alias history. Unverified or conflicting records stay separate. Review repair results in Drives. Do not downgrade against the migrated database.

The catalog stores references, size, timestamps and FFprobe metadata. Original files are read-only; the OS may update access times. Directory walks skip symlinks, known cache/media directories and the contents of FCP packages; hidden and private application folders depend on the selected scan mode. Scan only explicitly selected paths, not all connected media. No file uploads, automatic transcoding, analysis, remote service or AI API. Playback reads the explicitly selected source over loopback HTTP using short-lived opaque capability URLs, MIME types and single byte ranges; files are not copied to the browser's persistent storage by the application. The server binds to loopback only; do not expose it publicly.

## Media playback and scan history (v0.0.2.3)

Selecting an archive entry opens the Inspector. The previous version had a video-type glyph and a metadata loading notice, but no actual media element or streaming endpoint. This release adds both, with native play/pause/seek controls. Playback starts only when you press Play. A supported video or audio file is read directly from its original location, with bounded-memory HTTP byte ranges. No transcoding or preview cache is created. XML and Final Cut packages have no player. For unsupported browser codecs/containers (e.g. some MOV/HEVC/ProRes or camera formats), the inspector shows an error; try Safari or another compatible browser. If direct playback is insufficient, an explicitly requested bounded preview conversion is a possible later enhancement, not implemented here.

The Inspector follows desktop scrolling and has its own scroll area; the four main video values are followed by collapsible technical/file/storage/profile details. Image cataloging is not added in this release. Drive location is based on the OS-reported `Internal` flag when available; otherwise unknown, not guessed from a mount name. Offline drives retain their last reported location.

Expand **Scan history** in the sidebar. Each run is stored once (newest first; older entries available through Show older scans). New runs persist the original scan path, label, mode and distinct counts: added means a newly indexed path; updated means an existing path was reprocessed (including metadata retries within scans); reused means existing successful metadata was reused. These are catalog counts, not content fingerprints. A manually added file is not a new scan. Older scan runs lack these snapshots: unknown fields are explicitly labeled, and any displayed fallback source location is the current one. Interrupted runs have unknown exact duration. The additive SQLite v2 extension creates two new tables and an index without rewriting old records or raising user_version. Older v2 clients can still read/write the original tables; runs created by them have unknown detail counts.

## Local acceptance test for v0.0.2.3

1. Stop the existing server, pull with `git pull --ff-only`, start with `./start.command`. Keep the existing database; no rescan is required.
2. Select an online MP4/H.264 video; press Play, pause and seek. Select a DJI WAV and listen; switch quickly between several media entries and verify the inspector and player stay in sync.
3. Select XML/FCPXML (no media player), an unavailable drive entry (clear offline message), and an unsupported codec if available (readable error rather than silent failure).
4. Scroll a long list and select a visible row. Check the right Inspector stays visible on desktop, its own details scroll, the original list position remains, and long paths are truncated with a full path tooltip.
5. Expand Scan history. Repeat a small scan with unchanged files, add/modify a disposable copy and scan again. Check counts, modes, dates, restart persistence and that old runs don't invent counts.
6. Verify dark/light contrast and compact list on your MacBook, error dismissal, and real internal/external/unknown drive icons. Inspect media metadata and profile controls in collapsed sections.

Automated tests: 40 Python regressions (including HTTP full/range/suffix/HEAD, origin guards, file changes, disconnected sources, actual FFmpeg video/audio decode over HTTP, history persistence and legacy v2 compatibility) and 10 dependency-free JS behavior checks passed on Linux. An actual browser smoke test was attempted; the Chromium executable is unavailable in this environment. UI layout, native browser playback/codec support, Safari and real macOS drive classification require local acceptance.

## Local acceptance test for v0.0.2.2

Stop the old server, pull the update and start again. No additional database migration or archive rescan is needed for this UI release.

- Choose each visible mode and check the start button label; confirm deep and whole-volume scans still require explicit approval.
- Start a small scan. Check the bottom-right running notification, result and four-second fade. Pause/resume/cancel if the scan lasts long enough; verify a second scan cannot start concurrently.
- Refresh drive availability and add a single file. Repeated clicks must not perform the same in-flight action twice. Errors remain until dismissed; warnings expire after nine seconds.
- Verify queued work completion/failure notifications and that automatic unchanged background refreshes stay quiet.
- In Drives, verify the saved mode and exclusion count. Expand any grouped possible macOS path records: both separate source rows and results remain accessible. Grouping is presentation-only.
- Run the dependency-free UI behavior tests with `node tests/test_ui.js`. The optional Playwright browser smoke test is described below; visual browser acceptance requires an installed browser.

## Local acceptance test for v0.0.2.1

- Before updating, note archive count and stop the app. After starting v0.0.2.1, verify the local `.before-v2` backup and that existing entries remain. Compare known alternate-path duplicates; distinct copies must remain separate. Inspect repair report in Drives.
- Add a real MOV during a scan, verify queued status, finish/cancel the scan and wait for processing, then restart and verify the entry persists.
- Scan two small folders on separate drives, note counts and metadata results. Safely eject one, check offline status; reconnect, wait for refresh (or click **Refresh availability**), and verify the same drive/file IDs are online without rescanning. For weak identity, test explicit reconnection before considering a new scan.
- Confirm read-only NTFS access where applicable; spot-check that source file sizes/modification times are unchanged. Test a known Final Cut library package and FCPXML file; they should be cataloged without scanning package contents.
- Test Smart/Selected folder/Deep scans with a small test folder and exclusions, confirm empty paths and unconfirmed whole-volume/deep scans are refused. Select a broken media entry, read error and retry after correcting a disposable test copy.
- Check list/grid, filters, inspector collapse, native picker, light/dark mode and small viewport. Create an unknown DJI correction, then a confirmed example correction and verify raw time is not changed.
- Check environment with `python3 -m editing_dna.environment`. Record macOS, architecture, tool versions, available storage, Final Cut version and DJI model locally.

v0.0.1 Mac acceptance was confirmed by the owner. v0.0.2 user testing identified reconnection and archive stability issues. v0.0.2.1 has automated Linux coverage (simulated volumes and v1 migrations); real macOS/NTFS, native picker and browser visual acceptance remain open.

## Automated tests

```sh
python3 scripts/generate_fixtures.py  # only when fixtures/ is absent
python3 -m unittest discover -s tests -v
node --check editing_dna/static/app.js
bash -n start.command
```

Tests cover media integrity, persistent SQLite records, incremental scanning, simulated volume identity and reconnection, offline and missing records, package boundaries, device profiles, flexible schema, operation immutability and local API safeguards. Generated fixtures are ignored by Git; the XML fixture is synthetic and not validated in Final Cut. Optional browser smoke test: `python3 scripts/smoke_browser.py` (requires Playwright and working Chromium).

## Project structure

- `editing_dna/media.py` — read-only media inspection
- `editing_dna/catalog.py` — persistent index, scan jobs and schema
- `editing_dna/volumes.py` — mount identity and APFS alias normalization
- `editing_dna/migration.py` — database backup, schema migration and safe alias merge
- `editing_dna/environment.py` — environment and dependency checks
- `editing_dna/server.py` — local HTTP API
- `editing_dna/static/` — browser interface
- `scripts/` and `tests/` — synthetic fixtures and regression tests
- [Architecture](docs/architecture.md) · [Roadmap](TODO.md) · [Changelog](CHANGELOG.md) · [Contributing](CONTRIBUTING.md)

## License

MIT. See [LICENSE](LICENSE). Editing DNA is an independent project, not affiliated with Apple or DJI.
