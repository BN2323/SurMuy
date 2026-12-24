"""Control SurMuy on Linux from a terminal or a desktop keyboard shortcut.

    python surmuy_ctl.py toggle              # open or hide the chat panel
    python surmuy_ctl.py region              # drag a region and send it
    python surmuy_ctl.py install-shortcuts   # add GNOME keyboard shortcuts
    python surmuy_ctl.py install-shortcuts --ocr   # also add the OCR watch shortcuts
    python surmuy_ctl.py remove-shortcuts

If SurMuy is not running, any command except quit starts it first.
"""

import argparse
import ast
from pathlib import Path
import shutil
import subprocess
import sys

from instance import COMMANDS, send

APP = Path(__file__).resolve().with_name("screen_chat.py")
CONTROL = Path(__file__).resolve()
MEDIA_KEYS = "org.gnome.settings-daemon.plugins.media-keys"
BINDING_SCHEMA = MEDIA_KEYS + ".custom-keybinding"
BINDING_ROOT = "/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings/"
SHORTCUTS = {
    "toggle": "<Primary><Shift>space",
    "region": "<Primary><Shift>1",
    "desktop": "<Primary><Shift>2",
    "repeat": "<Primary><Shift>3",
    "voice": "<Primary><Shift>4",
    "quit": "<Primary><Shift>q",
}
OCR_SHORTCUTS = {
    "ocr-watch": "<Primary><Alt>q",
    "ocr-manual": "<Primary><Alt>w",
    "ocr-reread": "F8",
    "ocr-show": "<Primary><Alt>v",
    "ocr-stop": "<Primary><Alt>s",
}


def launch(command):
    arguments = [sys.executable, "-B", str(APP)]
    if command not in ("show", "toggle"):
        arguments += ["--command", command]
    subprocess.Popen(arguments, cwd=APP.parent.parent, start_new_session=True,
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def gsettings(*arguments):
    result = subprocess.run(["gsettings", *arguments], capture_output=True, text=True)
    if result.returncode:
        raise SystemExit(result.stderr.strip() or "gsettings failed.")
    return result.stdout.strip()


def gvariant_string(text):
    """Quote text as a GVariant string so gsettings stores it verbatim."""
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'


def binding_paths():
    value = gsettings("get", MEDIA_KEYS, "custom-keybindings")
    value = value.removeprefix("@as ")
    return list(ast.literal_eval(value))


def install_shortcuts(with_ocr):
    if not shutil.which("gsettings"):
        raise SystemExit("gsettings was not found. Add shortcuts in your desktop's keyboard settings that run:\n"
                         f"  {sys.executable} {CONTROL} <command>")
    shortcuts = {**SHORTCUTS, **(OCR_SHORTCUTS if with_ocr else {})}
    paths = [path for path in binding_paths() if "/surmuy-" not in path]
    taken = {gsettings("get", f"{BINDING_SCHEMA}:{path}", "binding").strip("'"): path for path in paths}
    for command, keys in shortcuts.items():
        if keys in taken:
            name = gsettings("get", f"{BINDING_SCHEMA}:{taken[keys]}", "name").strip("'")
            print(f"Warning: {keys} is already used by your shortcut \"{name}\"; GNOME will run only one.")
        path = f"{BINDING_ROOT}surmuy-{command}/"
        target = f"{BINDING_SCHEMA}:{path}"
        gsettings("set", target, "name", gvariant_string(f"SurMuy: {COMMANDS[command]}"))
        gsettings("set", target, "command", gvariant_string(f"'{sys.executable}' -B '{CONTROL}' {command}"))
        gsettings("set", target, "binding", gvariant_string(keys))
        paths.append(path)
    gsettings("set", MEDIA_KEYS, "custom-keybindings", str(paths))
    for command, keys in shortcuts.items():
        print(f"  {keys:<24} {COMMANDS[command]}")
    print("Shortcuts added. Change them in Settings › Keyboard › Keyboard Shortcuts › Custom Shortcuts.")


def remove_shortcuts():
    paths = binding_paths()
    kept = [path for path in paths if "/surmuy-" not in path]
    for path in paths:
        if path not in kept:
            subprocess.run(["gsettings", "reset-recursively", f"{BINDING_SCHEMA}:{path}"],
                           capture_output=True)
    gsettings("set", MEDIA_KEYS, "custom-keybindings", str(kept))
    print(f"Removed {len(paths) - len(kept)} SurMuy shortcut(s).")


def main():
    parser = argparse.ArgumentParser(description="Control SurMuy on Linux.")
    parser.add_argument("command", choices=[*COMMANDS, "install-shortcuts", "remove-shortcuts"])
    parser.add_argument("--ocr", action="store_true", help="With install-shortcuts: add the OCR watch keys too.")
    args = parser.parse_args()
    if args.command == "install-shortcuts":
        install_shortcuts(args.ocr)
    elif args.command == "remove-shortcuts":
        remove_shortcuts()
    elif not send(args.command) and args.command != "quit":
        launch(args.command)


if __name__ == "__main__":
    main()
