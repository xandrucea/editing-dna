#!/bin/bash
set -e
cd "$(dirname "$0")"
if ! command -v python3 >/dev/null 2>&1; then
  echo "Python 3 fehlt. Bitte README.md lesen."
  exit 1
fi
python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3,9) else 1)' || {
  echo "Python 3.9 oder neuer erforderlich."; exit 1;
}
exec python3 -m editing_dna.server "$@"
