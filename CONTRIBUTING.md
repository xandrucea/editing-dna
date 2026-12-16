# Contributing to Editing DNA

Contributions are welcome. Start with [TODO.md](TODO.md), the single authoritative roadmap. Work in small, testable changes and discuss substantial changes before implementation. Do not introduce milestones ahead of their planned scope.

## Development

1. Fork and clone the repository. Create a branch from `main`.
2. Follow the [installation instructions](README.md); generate synthetic fixtures locally.
3. Keep source code, interface text and public documentation in English. Separate media management, analysis, Cut Replay and Final Cut integration.
4. Run `python3 -m unittest discover -s tests -v`; run `node tests/test_ui.js` and check changed JS with `node --check editing_dna/static/app.js` and shell with `bash -n start.command`.
5. Update TODO.md and CHANGELOG.md, distinguishing actual test results from pending local acceptance.
6. Open a pull request with the scope, tests, environment and known limitations. Keep unrelated changes separate.

## Safety and reports

- Never modify, delete or move original media, or commit personal paths, original videos, screenshots showing private data, credentials, real project XML, databases or caches.
- Prefer deterministic mathematics and existing libraries over generative AI; consider CPU, storage and Intel Mac compatibility.
- Use synthetic reproducible cases and sanitized logs. For security concerns, avoid posting exploit details or personal data publicly.
- Final Cut interoperability requires actual macOS tests; do not claim success from XML validation alone.

Contributions are provided under the project's MIT license. Submit only material you have the right to contribute.
