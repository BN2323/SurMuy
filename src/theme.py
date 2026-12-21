"""Dark and light color palettes shared by every SurMuy window."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Palette:
    name: str
    background: str
    surface: str
    field: str
    border: str
    foreground: str
    muted: str
    accent: str
    accent_hover: str
    accent_pressed: str
    on_accent: str
    mint: str
    user_bubble: str
    hover: str
    pressed: str
    selection: str
    bubble_selection: str
    list_selection: str
    scroll_thumb: str
    scroll_hover: str
    code_background: str
    code_heading: str
    code_label: str
    code_selection: str
    inline_code_background: str
    inline_code_foreground: str
    keyword: str
    string: str
    number: str
    comment: str
    function: str
    row_hover: str
    selected: str
    offline: str
    warning: str


DARK = Palette(
    name="dark",
    background="#14171b", surface="#1b2026", field="#222830", border="#3b4451",
    foreground="#f2f5f8", muted="#aab5c3",
    accent="#a6d4ff", accent_hover="#c0e1ff", accent_pressed="#94c2f0", on_accent="#142333",
    mint="#9ed9c4", user_bubble="#293b4e", hover="#303a46", pressed="#394756",
    selection="#354e68", bubble_selection="#476487", list_selection="#344756",
    scroll_thumb="#526071", scroll_hover="#78899c",
    code_background="#141a22", code_heading="#27303a", code_label="#c9d4df", code_selection="#364e69",
    inline_code_background="#252e39", inline_code_foreground="#d0e5fa",
    keyword="#c8b5ff", string="#a9d6a3", number="#f5c28b", comment="#9ca9b7", function="#8dcaff",
    row_hover="#2a323c", selected="#22344a", offline="#5d6876", warning="#f2c28d",
)
LIGHT = Palette(
    name="light",
    background="#f3f5f8", surface="#ffffff", field="#e9edf2", border="#bcc6d1",
    foreground="#1b232d", muted="#525e6c",
    accent="#1f5f9f", accent_hover="#2a70b5", accent_pressed="#184d83", on_accent="#ffffff",
    mint="#1f6b52", user_bubble="#d8e8f8", hover="#dde3ea", pressed="#cfd7e0",
    selection="#b9d6f3", bubble_selection="#a9caea", list_selection="#c5dcf3",
    scroll_thumb="#b3bdc9", scroll_hover="#8d9aa9",
    code_background="#f7f9fb", code_heading="#e6ebf1", code_label="#3f4c5a", code_selection="#b9d6f3",
    inline_code_background="#e9edf2", inline_code_foreground="#1f4568",
    keyword="#6b3fb5", string="#2f6f2b", number="#9a4f00", comment="#5f6c7a", function="#1c62a6",
    row_hover="#e1e6ec", selected="#d3e4f6", offline="#8b97a5", warning="#8a4b00",
)

# The active palette. Read it as theme.colors so a switch is picked up.
colors = DARK


def use_light(enabled):
    global colors
    colors = LIGHT if enabled else DARK
