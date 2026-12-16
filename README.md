# Editing DNA

**A local-first toolkit for finding, preparing and eventually editing footage — with every decision traceable.**

Editing DNA is a macOS-oriented project for filmmakers who work with scattered archives, camera footage, external microphones and screen recordings. It aims to turn raw media into editable projects for Final Cut Pro without changing the source files.

**Current version: v0.0.2 · Persistent media archive.** Media management is working; matching and automatic editing are not yet implemented.

## What works today

- Inspect video/audio files locally using FFprobe.
- Explicitly add files or recursively scan chosen folders and drives. Metadata is persisted in SQLite without copying media.
- Reuse previously inspected files when size and modification time are unchanged.
- Track known drives, offline entries and scan sources. Filter by type, drive, availability, modified date, metadata state and search.
- Catalog FCPXML/XML, FCPXMLD and Final Cut library/backup packages without opening their internal media or importing timelines.
- Light theme (default), optional dark mode, list/grid views, collapsible inspector, separate synthetic test media.
- Manual device time profiles with date ranges and an unknown offset option; show corrected times separately from originals.
- Database foundations for flexible session memberships, variants and Cut Replay operation history; no matching, editing or replay UI yet.

## Roadmap

| Milestone | Capabilities |
| --- | --- |
| 0.0.1 | Local media inspector |
| 0.0.2 | Persistent catalog, external drives, light UI, flexible relationship schema |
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

1. **Archive → Choose file** (macOS), or paste an absolute path and click **Add file**. A file only enters the archive after explicit addition.
2. **Scan folder** opens the macOS picker, or use the path field to scan a chosen folder or drive. Scan a small folder first. Cancel or pause at a file boundary; completed entries remain stored. A new scan after interruption reuses unchanged metadata. A scan still walks directory entries.
3. Search, switch between List/Grid, choose a drive or type, filter metadata errors, or filter by file modification dates (UTC, not recording time). A screen-recording candidate is based on name, not confirmed content.
4. Select an entry to see its metadata in the right inspector. Cataloged XML and packages have no imported timeline or track metadata.
5. Under **Drives**, refresh known volume availability after safely disconnecting/reconnecting a drive. Offline entries remain visible. Use Scan again for a known source; if a drive mounts under a new path, scan that path. An actual volume UUID reuses the known identity; if none is available, a weaker fallback using mount path/device/inode/birth time is used and may require recataloging on reconnect. A change of signature never silently merges drives. Missing files are flagged after a complete source scan; availability is last checked, not continuous monitoring.
6. **Device profiles**: add a profile, optional validity dates, a correction in hours (positive adds time; negative subtracts), and the known clock basis. Leave offset blank if unknown. Assign the profile to an archive file using the inspector. Original and corrected timestamps are separate. BWF date/time may be combined as an explicitly derived timestamp, without guessing timezone. DST/timezone conversions are not inferred.
7. **Tools → Media inspector** still reads individual source files without adding them. Use synthetic samples for demonstrations; they are excluded from the personal archive.

## Data and privacy

Database location on macOS:
```
~/Library/Application Support/Editing DNA/catalog.sqlite3
```

On Linux the database defaults to `$XDG_DATA_HOME/editing-dna/catalog.sqlite3` (or `~/.local/share/editing-dna/catalog.sqlite3`). To use a dedicated test database, specify `bash start.command --database /absolute/path/to/test-data/catalog.sqlite3`. Use a dedicated database directory, not an archive folder. Stop the application before copying/backing up the database. Do not commit or upload it; it contains private file paths and metadata.

The catalog stores references, size, timestamps and FFprobe metadata. Original files are read-only; the OS may update access times. Directory walks skip symlinks, hidden directories, known cache/media directories and the contents of FCP packages. Scan only explicitly selected paths, not all connected media. No file uploads, transcoding, analysis, remote service or AI API. The server binds to loopback only; do not expose it publicly.

## Local acceptance test for v0.0.2

- Add a real MOV, MP4 and DJI WAV (copies are fine for testing); quit and restart, verify they remain in Archive.
- Scan two small folders on separate drives, note counts and metadata results. Safely eject one, click **Drives → Refresh availability** and check offline status; reconnect, refresh, rescan, and check unchanged files are reused.
- Confirm read-only NTFS access where applicable; spot-check that source file sizes/modification times are unchanged. Test a known Final Cut library package and FCPXML file; they should be cataloged without scanning package contents.
- Check list/grid, filters, inspector collapse, native picker, light/dark mode and small viewport. Create an unknown DJI correction, then a confirmed example correction and verify raw time is not changed.
- Check environment with `python3 -m editing_dna.environment`. Record macOS, architecture, tool versions, available storage, Final Cut version and DJI model locally.

v0.0.1 Mac acceptance was confirmed by the owner. v0.0.2 has automated Linux coverage (including simulated volumes); real macOS/NTFS, native picker and browser visual acceptance remain open.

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
- `editing_dna/volumes.py` — mount identity
- `editing_dna/environment.py` — environment and dependency checks
- `editing_dna/server.py` — local HTTP API
- `editing_dna/static/` — browser interface
- `scripts/` and `tests/` — synthetic fixtures and regression tests
- [Architecture](docs/architecture.md) · [Roadmap](TODO.md) · [Changelog](CHANGELOG.md) · [Contributing](CONTRIBUTING.md)

## License

MIT. See [LICENSE](LICENSE). Editing DNA is an independent project, not affiliated with Apple or DJI.
