#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
mkdir -p logs

echo "Local PO Invoice Checker is starting..."
echo "This app runs locally only."
echo "Do not close this window while using the app."

find_python() {
  for cmd in python3 python; do
    if command -v "$cmd" >/dev/null 2>&1; then
      if "$cmd" - <<'PY' >/dev/null 2>&1
import sys
raise SystemExit(0 if sys.version_info >= (3, 10) else 1)
PY
      then
        echo "$cmd"
        return 0
      fi
    fi
  done
  return 1
}

PYTHON_BIN="$(find_python || true)"
if [[ -z "$PYTHON_BIN" ]]; then
  echo "Python 3.10+ is required. Install it from https://www.python.org/downloads/ then run this again."
  echo "Linux guidance: use your distro package manager, for example apt, dnf, yum, pacman, or zypper."
  exit 1
fi

"$PYTHON_BIN" scripts/check_prereqs.py --platform linux --run
