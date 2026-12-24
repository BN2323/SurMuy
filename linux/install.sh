#!/usr/bin/env bash
# Set up SurMuy on Linux: a virtualenv, an app-menu launcher and, with
# --shortcuts, GNOME keyboard shortcuts. Run it again after moving the folder.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VENV="$ROOT/.venv"
SHORTCUTS=0
GESTURE=0
OCR_KEYS=""
for argument in "$@"; do
    case "$argument" in
        --shortcuts) SHORTCUTS=1 ;;
        --ocr) OCR_KEYS="--ocr" ;;
        --gesture) GESTURE=1 ;;
        -h|--help)
            echo "Usage: linux/install.sh [--shortcuts] [--ocr] [--gesture]"
            echo "  --shortcuts  add GNOME keyboard shortcuts (Ctrl+Shift+Space, Ctrl+Shift+1/2/3/4, Ctrl+Shift+Q)"
            echo "  --ocr        with --shortcuts, also add the OCR watch keys (Ctrl+Alt+Q/W/V/S, F8)"
            echo "  --gesture    install the GNOME extension that mouse-gesture capture needs on Wayland"
            exit 0 ;;
        *) echo "Unknown option: $argument" >&2; exit 2 ;;
    esac
done

if command -v pacman >/dev/null; then
    TK=tk; GI="python-gobject libsecret"; OCR="tesseract tesseract-data-eng tesseract-data-fra"; INSTALL="sudo pacman -S --needed"
elif command -v apt-get >/dev/null; then
    TK="python3-tk python3-venv"; GI="python3-gi gir1.2-secret-1"; OCR="tesseract-ocr tesseract-ocr-fra"; INSTALL="sudo apt install"
elif command -v dnf >/dev/null; then
    TK=python3-tkinter; GI="python3-gobject libsecret"; OCR="tesseract tesseract-langpack-fra"; INSTALL="sudo dnf install"
else
    TK="Tk for Python"; GI="PyGObject and libsecret"; OCR="tesseract"; INSTALL="install"
fi

missing=()
python3 -c "import tkinter" 2>/dev/null || missing+=($TK)
python3 -c "import gi; gi.require_version('Secret', '1'); gi.require_version('Gio', '2.0')" 2>/dev/null \
    || missing+=($GI)
if ((${#missing[@]})); then
    echo "SurMuy needs these system packages first:"
    echo "  $INSTALL ${missing[*]}"
    exit 1
fi
if ! command -v tesseract >/dev/null; then
    echo "Note: OCR is optional and needs Tesseract:  $INSTALL $OCR"
fi

echo "Creating the virtualenv in $VENV"
python3 -m venv --system-site-packages "$VENV"
"$VENV/bin/python" -m pip install --quiet --upgrade pip
"$VENV/bin/python" -m pip install --quiet -r "$ROOT/requirements.txt"

ICONS="${XDG_DATA_HOME:-$HOME/.local/share}/icons/hicolor/256x256/apps"
APPS="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
mkdir -p "$ICONS" "$APPS"
"$VENV/bin/python" - "$ROOT/src/screen_reader.ico" "$ICONS/surmuy.png" <<'PY'
import sys
from PIL import Image
with Image.open(sys.argv[1]) as icon:
    sizes = sorted(icon.info.get("sizes", {icon.size}))
    icon.size = sizes[-1]
    icon.convert("RGBA").resize((256, 256), Image.Resampling.LANCZOS).save(sys.argv[2])
PY

cat > "$APPS/surmuy.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=SurMuy
Comment=Screenshot chat with AI models
Exec="$VENV/bin/python" -B "$ROOT/src/surmuy_ctl.py" show
Icon=surmuy
Terminal=false
Categories=Utility;
StartupWMClass=SurMuy
EOF
command -v update-desktop-database >/dev/null && update-desktop-database "$APPS" >/dev/null 2>&1 || true
echo "Added SurMuy to the app menu."

if ((SHORTCUTS)); then
    "$VENV/bin/python" -B "$ROOT/src/surmuy_ctl.py" install-shortcuts $OCR_KEYS
fi
if ((GESTURE)); then
    UUID="surmuy-pointer@surmuy.app"
    EXTENSIONS="${XDG_DATA_HOME:-$HOME/.local/share}/gnome-shell/extensions"
    mkdir -p "$EXTENSIONS/$UUID"
    cp "$ROOT/linux/gnome-extension/$UUID/"* "$EXTENSIONS/$UUID/"
    enabled="$(gsettings get org.gnome.shell enabled-extensions)"
    if [[ "$enabled" != *"'$UUID'"* ]]; then
        gsettings set org.gnome.shell enabled-extensions "$(python3 -c '
import ast, sys
current = sys.argv[1].removeprefix("@as ")
print(str(list(ast.literal_eval(current)) + [sys.argv[2]]))' "$enabled" "$UUID")"
    fi
    echo "Installed the SurMuy Pointer GNOME extension. Log out and back in to load it."
    if [[ "$(gsettings get org.gnome.shell disable-user-extensions)" == "true" ]]; then
        echo "Note: GNOME's user extensions are switched off on this computer, so it will not run until"
        echo "you turn them on (this also starts your other extensions):"
        echo "  gsettings set org.gnome.shell disable-user-extensions false"
    fi
fi
echo "Done. Start it from the app menu, or run: $VENV/bin/python $ROOT/src/surmuy_ctl.py show"
