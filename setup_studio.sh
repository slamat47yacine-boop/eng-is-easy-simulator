#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
PY="${PYTHON:-python3}"
if ! command -v g++ >/dev/null && ! command -v c++ >/dev/null; then
    echo "Install a C++ compiler first: sudo apt install g++" >&2
    exit 1
fi
if ! "$PY" -c 'import tkinter' >/dev/null 2>&1; then
    echo "Tkinter is missing for $PY. On Kali/Debian: sudo apt install python3-tk" >&2
    exit 1
fi
if [[ ! -x .studio-venv/bin/python ]]; then
    "$PY" -m venv .studio-venv
fi
.studio-venv/bin/python -m pip install --upgrade pip
.studio-venv/bin/python -m pip install -r requirements-studio.txt
if [[ "${1:-}" == "--ml" ]]; then
    .studio-venv/bin/python -m pip install -r requirements-studio-ml.txt
fi
.studio-venv/bin/python -c 'from studio.engine import build_engine; print("Native engine:",build_engine())'
echo "Run ./run_studio.sh"
