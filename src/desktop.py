"""Platform differences for screen capture, monitors, fonts and window placement.

Windows keeps its original behavior. Linux supports X11 directly and Wayland
through the XDG desktop portal; Tk itself runs under XWayland there, so every
coordinate the app handles is an X coordinate.
"""

from contextlib import contextmanager
import os
from pathlib import Path
import sys
import time
from uuid import uuid4

import mss
from PIL import Image

IS_WINDOWS = sys.platform == "win32"
IS_LINUX = sys.platform.startswith("linux")
IS_WAYLAND = IS_LINUX and (os.environ.get("XDG_SESSION_TYPE") == "wayland"
                           or bool(os.environ.get("WAYLAND_DISPLAY")))

if IS_WINDOWS:
    from pywintypes import error as PlatformError
    UI_FONT = "Segoe UI"
    SYMBOL_FONT = "Segoe UI Symbol"
    MONO_FONT = "Consolas"
else:
    PlatformError = OSError
    # Fontconfig aliases resolve to the desktop's own sans-serif and monospace faces.
    UI_FONT = "Sans"
    SYMBOL_FONT = "Sans"
    MONO_FONT = "Monospace"


def semibold(size):
    """A semibold UI font; Tk on Linux only offers normal and bold weights."""
    return ("Segoe UI Semibold", size) if IS_WINDOWS else (UI_FONT, size, "bold")


def desktop_bounds():
    """The virtual desktop spanning all monitors, as an mss monitor dict."""
    with mss.mss() as screen:
        return dict(screen.monitors[0])


def monitors():
    with mss.mss() as screen:
        return [dict(monitor) for monitor in screen.monitors]


def grab_screen(monitor=0, region=None):
    """Capture a monitor (0 = all, 1 = primary) or an (x, y, width, height) region."""
    if IS_WAYLAND:
        return _grab_wayland(monitor, region)
    with mss.mss() as screen:
        if region is not None:
            x, y, w, h = region
            raw = screen.grab({"left": x, "top": y, "width": w, "height": h})
        else:
            # mss monitors: index 0 = all, 1 = primary, 2+ = others
            choices = screen.monitors
            if monitor < 0 or monitor >= len(choices):
                raise SystemExit(
                    f"Monitor {monitor} not available. "
                    f"Valid: 0..{len(choices) - 1} (found {len(choices) - 1} display(s))."
                )
            raw = screen.grab(choices[monitor])
        return Image.frombytes("RGB", raw.size, raw.bgra, "raw", "BGRX")


def _grab_wayland(monitor, region):
    image = shell_screenshot() or portal_screenshot()
    layout = monitors()
    bounds = layout[0]
    if region is None:
        if monitor < 0 or monitor >= len(layout):
            raise SystemExit(f"Monitor {monitor} not available. Valid: 0..{len(layout) - 1}.")
        if monitor == 0:
            return image
        selected = layout[monitor]
        region = (selected["left"], selected["top"], selected["width"], selected["height"])
    # The portal image can be larger than the X screen when the desktop is scaled.
    scale_x = image.width / bounds["width"]
    scale_y = image.height / bounds["height"]
    x, y, w, h = region
    left, top = (x - bounds["left"]) * scale_x, (y - bounds["top"]) * scale_y
    box = (round(left), round(top), round(left + w * scale_x), round(top + h * scale_y))
    return image.crop(box)


def shell_screenshot():
    """A full-desktop screenshot from the SurMuy GNOME extension: no flash, no sound.

    None when the extension isn't loaded (or is an older copy), so the portal takes over.
    """
    try:
        import gi
        gi.require_version("Gio", "2.0")
        from gi.repository import Gio, GLib
        bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        reply = bus.call_sync("org.gnome.Shell", "/app/surmuy/Pointer", "app.surmuy.Pointer", "Screenshot",
                              None, GLib.VariantType("(s)"), Gio.DBusCallFlags.NONE, 10_000, None)
    except Exception:
        return None
    path = Path(reply.unpack()[0])
    try:
        with Image.open(path) as shot:
            return shot.convert("RGB")
    except OSError:
        return None
    finally:
        try:
            path.unlink()
        except OSError:
            pass


def portal_screenshot(timeout=60):
    """Take a non-interactive full-desktop screenshot through org.freedesktop.portal.Screenshot."""
    try:
        import gi
        gi.require_version("Gio", "2.0")
        from gi.repository import Gio, GLib
    except (ImportError, ValueError) as problem:
        raise RuntimeError("Wayland screenshots need PyGObject (python-gobject).") from problem

    with muted_event_sounds(Gio):
        return _portal_screenshot(Gio, GLib, timeout)


@contextmanager
def muted_event_sounds(Gio):
    """GNOME plays a shutter sound for every portal screenshot; mute event sounds just for the capture."""
    settings = None
    try:
        source = Gio.SettingsSchemaSource.get_default()
        if source is not None and source.lookup("org.gnome.desktop.sound", True):
            settings = Gio.Settings.new("org.gnome.desktop.sound")
            if settings.get_boolean("event-sounds"):
                settings.set_boolean("event-sounds", False)
                Gio.Settings.sync()
            else:
                settings = None  # Already quiet: leave the user's choice alone.
    except Exception:
        settings = None
    try:
        yield
    finally:
        if settings is not None:
            time.sleep(.3)  # The shell plays the sound as the capture completes.
            settings.set_boolean("event-sounds", True)
            Gio.Settings.sync()


def _portal_screenshot(Gio, GLib, timeout):
    bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
    token = "surmuy" + uuid4().hex
    sender = bus.get_unique_name().lstrip(":").replace(".", "_")
    handle = f"/org/freedesktop/portal/desktop/request/{sender}/{token}"
    context = GLib.MainContext.new()
    context.push_thread_default()
    try:
        loop = GLib.MainLoop.new(context, False)
        result = {}

        def on_response(_connection, _sender, _path, _interface, _signal, parameters):
            code, values = parameters.unpack()
            result["code"] = code
            result["uri"] = values.get("uri")
            loop.quit()

        def on_timeout():
            loop.quit()
            return False

        subscription = bus.signal_subscribe(
            "org.freedesktop.portal.Desktop", "org.freedesktop.portal.Request", "Response",
            handle, None, Gio.DBusSignalFlags.NONE, on_response)
        try:
            options = {"handle_token": GLib.Variant("s", token),
                       "interactive": GLib.Variant("b", False)}
            bus.call_sync("org.freedesktop.portal.Desktop", "/org/freedesktop/portal/desktop",
                          "org.freedesktop.portal.Screenshot", "Screenshot",
                          GLib.Variant("(sa{sv})", ("", options)), GLib.VariantType("(o)"),
                          Gio.DBusCallFlags.NONE, -1, None)
            timer = GLib.timeout_source_new_seconds(timeout)
            timer.set_callback(on_timeout)
            timer.attach(context)
            loop.run()
            timer.destroy()
        finally:
            bus.signal_unsubscribe(subscription)
    except GLib.Error as problem:
        raise RuntimeError(f"The screenshot portal failed: {problem.message}") from None
    finally:
        context.pop_thread_default()

    if "code" not in result:
        raise RuntimeError("The screenshot portal did not answer in time.")
    if result["code"] != 0 or not result["uri"]:
        raise RuntimeError("Screenshot permission was denied or the capture was cancelled.")
    path = Path(Gio.File.new_for_uri(result["uri"]).get_path())
    try:
        with Image.open(path) as shot:
            image = shot.convert("RGB")
    finally:
        # The portal saves each capture as a file; it is only needed in memory.
        try:
            path.unlink()
        except OSError:
            pass
    return image


def work_area(point):
    """(left, top, right, bottom) of the monitor holding point, or of the primary one."""
    if IS_WINDOWS:
        import win32api
        import win32con
        handle = win32api.MonitorFromPoint(point, win32con.MONITOR_DEFAULTTONEAREST)
        return win32api.GetMonitorInfo(handle)["Work"]
    layout = monitors()
    chosen = layout[1] if len(layout) > 1 else layout[0]
    if point is not None:
        x, y = point
        for monitor in layout[1:]:
            if (monitor["left"] <= x < monitor["left"] + monitor["width"]
                    and monitor["top"] <= y < monitor["top"] + monitor["height"]):
                chosen = monitor
                break
    return (chosen["left"], chosen["top"],
            chosen["left"] + chosen["width"], chosen["top"] + chosen["height"])


def cursor_position(widget=None):
    """The pointer position, or None where the desktop does not reveal it."""
    if IS_WINDOWS:
        import win32gui
        try:
            return win32gui.GetCursorPos()
        except PlatformError:
            return None
    if widget is None or IS_WAYLAND:
        # Wayland only reports the pointer while it is over one of this app's windows.
        return None
    return widget.winfo_pointerxy()


_shell_bus = None


def global_pointer(widget=None):
    """The pointer position anywhere on the desktop, or None if the desktop hides it.

    Windows and X11 report it directly. GNOME on Wayland reports it only through
    the SurMuy Pointer extension (linux/install.sh --gesture).
    """
    global _shell_bus
    if IS_WINDOWS or not IS_WAYLAND:
        return cursor_position(widget) if IS_WINDOWS or widget is None else widget.winfo_pointerxy()
    try:
        import gi
        gi.require_version("Gio", "2.0")
        from gi.repository import Gio, GLib
        if _shell_bus is None:
            _shell_bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        reply = _shell_bus.call_sync("org.gnome.Shell", "/app/surmuy/Pointer", "app.surmuy.Pointer", "Get",
                                     None, GLib.VariantType("(ii)"), Gio.DBusCallFlags.NONE, 250, None)
    except Exception:
        return None
    return reply.unpack()


def pointer_setup_hint():
    """Why global_pointer() returns None here, or "" when it works."""
    if IS_WINDOWS or not IS_WAYLAND or global_pointer() is not None:
        return ""
    return ("Mouse gestures need the SurMuy Pointer GNOME extension. Run linux/install.sh --gesture, "
            "then log out and back in.")


def notify(title, message):
    """Show a desktop notification; returns False if none could be sent."""
    if IS_WINDOWS:
        return False
    import shutil
    import subprocess
    command = shutil.which("notify-send")
    if not command:
        return False
    try:
        subprocess.run([command, "--app-name=SurMuy", "--expire-time=2000", title, message],
                       timeout=5, check=False)
    except (OSError, subprocess.SubprocessError):
        return False
    return True


def hidden_process():
    """Popen options that keep a console window from flashing up on Windows."""
    if IS_WINDOWS:
        import subprocess
        return {"creationflags": subprocess.CREATE_NO_WINDOW}
    return {}
