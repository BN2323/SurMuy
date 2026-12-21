"""Shared window styling and placement for each platform."""

import tkinter as tk

from desktop import IS_WINDOWS, work_area

if IS_WINDOWS:
    import ctypes

    import win32api
    import win32con
    import win32gui

import theme


def color_caption(window):
    dark = ctypes.c_int(theme.colors is theme.DARK)
    ctypes.windll.dwmapi.DwmSetWindowAttribute(
        ctypes.c_void_p(int(window.frame(), 0)), 20,
        ctypes.byref(dark), ctypes.sizeof(dark),
    )


def use_native_caption(window):
    """Ask Windows for a dark title bar. Linux window managers follow the system theme."""
    if not IS_WINDOWS:
        return

    def mapped(event):
        if event.widget is window:
            color_caption(window)

    window.bind("<Map>", mapped, add="+")


def set_tool_window(window):
    """Keep a window out of the Windows taskbar. Linux has no tray to reopen it from, so it stays listed."""
    if IS_WINDOWS:
        window.attributes("-toolwindow", True)


def modal_grab(window):
    """Route input to a dialog; X11 only grants a grab to a window that is already visible."""
    if not IS_WINDOWS:
        try:
            window.wait_visibility()
        except tk.TclError:
            return
    try:
        window.grab_set()
    except tk.TclError:
        pass


def set_icon(window, icon_file):
    """Set the window icon from the app's .ico file; returns the image to keep alive."""
    if IS_WINDOWS:
        window.iconbitmap(str(icon_file))
        return None
    from PIL import Image, ImageTk
    try:
        with Image.open(icon_file) as icon:
            image = ImageTk.PhotoImage(icon.convert("RGBA"), master=window)
    except OSError:
        return None
    window.iconphoto(True, image)
    return image


def center_dialog(window, parent):
    def position():
        if not window.winfo_exists():
            return
        if not IS_WINDOWS:
            parent.update_idletasks()
            center = (parent.winfo_rootx() + parent.winfo_width() // 2,
                      parent.winfo_rooty() + parent.winfo_height() // 2)
            width, height = window.winfo_reqwidth(), window.winfo_reqheight()
            left, top, right, bottom = work_area(center)
            x = max(left, min(center[0] - width // 2, right - width))
            y = max(top, min(center[1] - height // 2, bottom - height))
            window.geometry(f"+{x}+{y}")
            return
        owner = int(parent.frame(), 0)
        dialog = int(window.frame(), 0)
        x1, y1, x2, y2 = win32gui.GetWindowRect(owner)
        center = ((x1 + x2) // 2, (y1 + y2) // 2)
        x1, y1, x2, y2 = win32gui.GetWindowRect(dialog)
        width, height = x2 - x1, y2 - y1
        monitor = win32api.MonitorFromWindow(owner, win32con.MONITOR_DEFAULTTONEAREST)
        left, top, right, bottom = win32api.GetMonitorInfo(monitor)["Work"]
        x = max(left, min(center[0] - width // 2, right - width))
        y = max(top, min(center[1] - height // 2, bottom - height))
        win32gui.SetWindowPos(dialog, 0, x, y, 0, 0,
                              win32con.SWP_NOSIZE | win32con.SWP_NOZORDER | win32con.SWP_NOACTIVATE)

    if not IS_WINDOWS:
        window.update_idletasks()
        position()
        window.deiconify()
        return
    window.deiconify()
    window.update_idletasks()
    position()
    window.after_idle(position)
