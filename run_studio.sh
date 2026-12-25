#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
if [[ -x .studio-venv/bin/python ]]; then
    PY="$PWD/.studio-venv/bin/python"
else
    PY="${PYTHON:-python3}"
fi
if ! "$PY" -c 'import tkinter, numpy, matplotlib' >/dev/null 2>&1; then
    echo "Studio dependencies missing. Run ./setup_studio.sh first." >&2
    exit 1
fi
if [[ -z "${DISPLAY:-}" && -z "${WAYLAND_DISPLAY:-}" ]]; then
    echo "No graphical display detected. Use WSLg (Windows 11) or a Linux desktop." >&2
    echo "Headless simulation: $PY -m studio.cli examples/studio/rc_step.json --output rc.csv" >&2
    exit 1
fi
exec "$PY" -m studio.app "$@"
