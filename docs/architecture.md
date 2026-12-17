# Architecture — v0.0.3

Local browser application with a Python standard-library backend and SQLite, reducing install requirements on Intel macOS. FFprobe inspects containers/tracks. No generative AI.

```
Browser (HTML/CSS/JS)
  └── JSON API (127.0.0.1, token/origin checks)
        ├── Environment: local version and dependency checks
        ├── Native Picker: macOS choose file/folder (user action only)
        ├── Catalog: bounded/paginated queries, SQLite, scan worker
        │     ├── Volume identity (diskutil UUID / weaker fallback)
        │     ├── Read-only directory walk and incremental file records
        │     └── Device time profiles
        ├── Projects: explicit export → bounded FCPXML reader → SQLite snapshots and links
        ├── Media: path validation → FFprobe → structured metadata
        └── Playback: authenticated selection → expiring per-file capability → read-only HTTP ranges
```

Browser sends local paths or requests native pickers, not source content. Server and media logic are separate. FFprobe runs without shell and with a timeout. Allowed containers and protocols are restricted. Static access is limited to fixed UI routes; loopback-only host/origin/token checks for catalog and inspector POSTs, restrictive CSP. No protection from untrusted local processes; never expose this server to the network. Originals are never written. Playback uses a separate module; token-authenticated catalog ID or successful explicit inspection issues an opaque in-memory ticket, idle expiry two hours, maximum 64. Same-origin/Host guards, MIME and no-store/nosniff headers, HEAD and single-byte-range support, 256 KiB streaming chunks; indexed size/mtime and original drive identity checked at issuance and device/inode/size/mtime on each GET. No arbitrary path in a media GET; no conversion.

## Database

SQLite user_version 2 initializes transactionally; v1 is backed up with SQLite's backup API and then migrated; a higher/unknown schema version is rejected rather than overwritten. New connections enable foreign keys and use WAL. Database defaults outside repository or can be explicitly placed in a dedicated local work directory. Private paths are stored only locally. v0.0.2.3 adds scan_run_details and volume_locations tables plus a history index transactionally and retains user_version 2; v2 clients remain compatible. Older scan runs have unknown mode/count snapshots. New per-file counts are committed with the index entry, including on interrupted scans.

- Volume identity and source-relative paths determine file-instance identity; filesystem UUID or partition UUID preferred, fallback records mount path/device/inode/birth time and is not guaranteed stable/unique across reconnects. APFS firmlink aliases are normalized only when stat proves same file. Migration merges live aliases only when indexed metadata matches; preserve references and old ID mapping, retain conflicts and old scan source history. A file at the same indexed path keeps its ID; changed size/mtime re-probes the content, not a verified content identity. Conversions/backups are separate variants, not assumed duplicates.
- Scan sources, runs and memberships track seen entries. Each record is committed individually; one scan worker, one FFprobe per scanned media. Explicit standalone inspection is separately bounded. No full content decoding/hashing for the index.
- Walk only chosen roots; smart/folder/deep mode and source-relative exclusions; root and deep require confirmation. Skip symlinks, crossing device mount boundaries, known caches, application data/fixtures and FCP package contents. Unchanged successful metadata is reused. Errors are visible/filterable; interrupted/partial scans never mark unseen prior entries missing. Restart marks interrupted scans and re-run uses completed records.
- Volume availability is refreshed explicitly/on startup and periodically by a background maintenance worker. Discover mounted volume identities without scanning media. Same UUID at a new path retains IDs; ambiguous UUIDs are offline. Weak identities require explicit sample-validated reconnection when signature changes. A persistent local queue drains after scans, checks volume identity before add/retry, and retains results. Missing status discovered by complete source rescan, not continuous filesystem monitoring.
- Raw time values and provenance retained. Device profiles are manual, optional date range and signed seconds correction, no inferred timezone/DST or correction of filesystem times. A split BWF date/time can yield an explicitly derived value with unknown timezone.
- Session memberships independent of file identity: many-to-many source ranges and offsets (rational pairs), roles, status, provenance, locks and history. Separate recording and variant tables. Projects, versions, clips and operations are schema foundations only; operation rows append-only by triggers. No edit/replay behavior yet.

## FCPXML and local links

An explicit local path is read once with file fingerprint checks. Expat rejects internal subsets, custom entities and external DTDs. Limits include 32 MiB, depth 96, 200,000 elements, 20,000 assets and 2,000 timelines. A normal fcpxml doctype is allowed. Only recognized attributes are extracted. XML source URLs are strings for comparison and never authorize file or network access. Rational seconds are retained, including local start, offset and end where available. A retimed item has no computed source end.

Four additive tables preserve the v2 catalog. `xml_imports` identifies an export snapshot by canonical path and SHA-256. `xml_assets` stores source metadata and representations. `xml_timelines` stores timeline summaries and ordered items. `xml_links` stores only manual choices with file ID, size, modification time and confirmation time. A new snapshot is committed in one transaction. File aliases are resolved when looking up a choice.

The Projects UI requests 25 assets or clips per page. Candidate lookup builds a normalized filename-stem index from lightweight catalog fields per page, then reads probe data only for shortlisted files. Names are case-folded and NFC normalized. Contradictions block a likely result. A user can inspect, manually search and choose another source. Confirmation checks the current drive identity, regular file, size and mtime. A changed indexed fingerprint demotes a previous confirmation. Hash comparison runs only on demand, reads 1 MiB blocks and shares a single lock with imports. No source XML, library or media writes.

## Validation and later work

Linux tests cover schema, media, HTTP and simulated drive identity/reconnect. Owner confirmed v0.0.1 Mac acceptance; v0.0.2.3 has HTTP playback/seek, history and UI state tests; real Mac/NTFS, browser playback and visual acceptance remain open. Refer to TODO for next work; v0.0.3 adds synthetic FCPXML and local relinking tests. Audio matching, XML export, project assembly and replay are future milestones. App does not use a Final Cut SDK.
