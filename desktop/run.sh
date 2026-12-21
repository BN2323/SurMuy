#!/bin/sh
set -eu
cd "$(dirname "$0")"
python3 -c 'import tkinter; import sys; sys.exit(sys.version_info < (3, 10))' || {
    printf '%s\n' 'Install Python 3.10 or later with Tkinter and retry.' >&2
    exit 1
}
if [ ! -x .venv/bin/python ]; then
    python3 -m venv .venv
fi
if ! .venv/bin/python -c 'import PIL, pdfminer, mss' >/dev/null 2>&1; then
    .venv/bin/python -m pip install -r requirements.txt
fi
exec .venv/bin/python surmuy.py
