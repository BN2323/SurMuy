"""Tell whether the screen around SurMuy is mostly light or mostly dark."""

from PIL import Image, ImageDraw
import win32api
import win32con
import win32gui
import win32ui


SAMPLE = (96, 54)


def sample_monitor(point, exclude=None):
    """Return a small grayscale copy of the monitor at point, and a mask leaving out one rectangle."""
    monitor = win32api.MonitorFromPoint(point, win32con.MONITOR_DEFAULTTONEAREST)
    left, top, right, bottom = win32api.GetMonitorInfo(monitor)["Monitor"]
    width, height = right - left, bottom - top
    screen = win32gui.GetDC(0)
    try:
        source = win32ui.CreateDCFromHandle(screen)
        target = source.CreateCompatibleDC()
        bitmap = win32ui.CreateBitmap()
        try:
            bitmap.CreateCompatibleBitmap(source, *SAMPLE)
            target.SelectObject(bitmap)
            # Shrinking during the copy keeps this cheap enough to repeat on large monitors.
            target.StretchBlt((0, 0), SAMPLE, source, (left, top), (width, height), win32con.SRCCOPY)
            pixels = bitmap.GetBitmapBits(True)
        finally:
            target.DeleteDC()
            win32gui.DeleteObject(bitmap.GetHandle())
    finally:
        win32gui.ReleaseDC(0, screen)
    image = Image.frombuffer("RGB", SAMPLE, pixels, "raw", "BGRX", 0, 1).convert("L")
    mask = Image.new("L", SAMPLE, 255)
    if exclude is not None:
        x1, y1, x2, y2 = exclude
        ImageDraw.Draw(mask).rectangle((
            (x1 - left) * SAMPLE[0] // width, (y1 - top) * SAMPLE[1] // height,
            (x2 - left) * SAMPLE[0] // width, (y2 - top) * SAMPLE[1] // height,
        ), fill=0)
    return image, mask


def is_light(image, mask, current):
    """Judge the sampled pixels, keeping the current answer when the screen is evenly mixed."""
    histogram = image.histogram(mask)
    total = sum(histogram)
    if not total:
        return current
    share = sum(histogram[128:]) / total
    return share > 0.4 if current else share > 0.6
