"""One control for choosing the AI provider and its model.

The button shows the provider, the model and whether it is connected. It opens
a panel listing every provider with its connection state, a searchable list of
the selected provider's models, and shortcuts to connection settings.
"""

import tkinter as tk
from tkinter import ttk

import theme
from desktop import IS_WAYLAND, UI_FONT, semibold
from vision_agents import ACCOUNT, AUTOMATIC_MODEL, PROVIDER_CHOICES

SEARCH_AFTER = 8
RADIUS = 20
INSET_X, INSET_Y = 10, 3  # Keeps the labels clear of the rounded corners.
VISIBLE_MODELS = 8


def shorten(text, limit):
    return text if len(text) <= limit else text[:limit - 1] + "…"


def rounded_points(x1, y1, x2, y2, radius):
    """Corner points for a smoothed polygon that draws as a rounded rectangle."""
    r = radius
    return (x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2,
            x2 - r, y2, x1 + r, y2, x1, y2, x1, y2 - r, x1, y1 + r, x1, y1)


def model_title(model):
    return "Automatic" if model == AUTOMATIC_MODEL else model


class AgentPicker:
    def __init__(self, parent, chat):
        self.chat = chat
        # On GNOME Wayland a separate popup window gets covered by other apps, so the
        # panel is drawn inside the chat window there.
        self.inline = IS_WAYLAND
        self.visible_models = VISIBLE_MODELS
        self.popup = None
        self.body = None
        self.watch = None
        self.listing = None
        self.search_entry = None
        self.model_items = []
        self.search = tk.StringVar(parent)
        self.search.trace_add("write", lambda *_args: self.fill_models())

        colors = theme.colors
        field = colors.field
        # A canvas draws the rounded outline that matches the other buttons; the
        # labels sit on a frame inside it.
        button = tk.Canvas(parent, background=colors.background, highlightthickness=0, borderwidth=0,
                           cursor="hand2", takefocus=1)
        self.button = button
        self.fill = field
        self.shape = button.create_polygon(0, 0, 0, 0, smooth=True, fill=field, outline=colors.border)
        inner = tk.Frame(button, background=field)
        self.inner = inner
        self.inner_item = button.create_window(INSET_X, INSET_Y, anchor="nw", window=inner)
        button.bind("<Configure>", self.draw_button)
        inner.bind("<Configure>", lambda event: button.configure(
            height=inner.winfo_reqheight() + 2 * INSET_Y), add="+")
        button.bind("<FocusIn>", self.draw_button, add="+")
        button.bind("<FocusOut>", self.draw_button, add="+")
        self.dot = tk.Canvas(inner, width=10, height=10, background=field, highlightthickness=0)
        self.dot_mark = self.dot.create_oval(1, 1, 9, 9, fill=theme.colors.offline, outline="")
        self.dot.pack(side="left", padx=(2, 8))
        self.arrow = tk.Label(inner, text="▾", background=field, foreground=colors.muted)
        self.arrow.pack(side="right", padx=(4, 2))
        text = tk.Frame(inner, background=field)
        text.pack(side="left", fill="x", expand=True)
        self.name = tk.Label(text, font=semibold(10), anchor="w", background=field,
                             foreground=colors.foreground)
        self.name.pack(fill="x")
        self.detail = tk.Label(text, font=(UI_FONT, 8), anchor="w", background=field,
                               foreground=colors.muted)
        self.detail.pack(fill="x")
        self.button_parts = (inner, self.dot, text, self.name, self.detail, self.arrow)
        for widget in (button, *self.button_parts):
            widget.bind("<Button-1>", lambda event: self.toggle())
            widget.bind("<Enter>", lambda event: self.paint_button(theme.colors.row_hover))
            widget.bind("<Leave>", lambda event: self.paint_button(theme.colors.field))
        for key in ("<Return>", "<space>", "<Down>"):
            button.bind(key, lambda event: self.open())
        if self.inline:
            parent.winfo_toplevel().bind_all("<ButtonPress>", self.click_anywhere, add="+")

    # The button

    def paint_button(self, color):
        self.fill = color
        for widget in self.button_parts:
            widget.configure(background=color)
        self.draw_button()

    def draw_button(self, _event=None):
        button = self.button
        width, height = button.winfo_width(), button.winfo_height()
        if width < 4 or height < 4:
            return
        focused = button.focus_get() is button
        button.coords(self.shape, *rounded_points(1, 1, width - 2, height - 2, RADIUS))
        button.itemconfigure(self.shape, fill=self.fill,
                             outline=theme.colors.accent if focused else theme.colors.border)
        button.itemconfigure(self.inner_item, width=width - 2 * INSET_X, height=height - 2 * INSET_Y)

    def apply_theme(self):
        colors = theme.colors
        self.button.configure(background=colors.background)
        self.paint_button(colors.field)
        self.name.configure(foreground=colors.foreground)
        for label in (self.arrow, self.detail):
            label.configure(foreground=colors.muted)
        if self.popup is not None:
            self.popup.configure(background=colors.border)
        self.refresh()

    def state(self, provider):
        mode, connection = self.chat.connection(provider)
        ready = self.chat.provider_ready(provider)
        model = connection.get("model", AUTOMATIC_MODEL if mode == ACCOUNT else "")
        method = "Account" if mode == ACCOUNT else "API key"
        return ready, mode, model, method

    def refresh(self):
        provider = self.chat.provider.get()
        ready, _mode, model, method = self.state(provider)
        self.name.configure(text=provider)
        if ready:
            self.detail.configure(text=shorten(f"{model_title(model)} · {method}", 38))
        else:
            self.detail.configure(text="Not connected · set up")
        self.dot.itemconfigure(self.dot_mark, fill=theme.colors.mint if ready else theme.colors.offline)
        if self.popup is not None:
            typing = self.search_entry is not None and self.popup.focus_get() is self.search_entry
            self.build()
            if typing and self.search_entry is not None:
                self.search_entry.focus_set()
                self.search_entry.icursor("end")

    # The panel

    def toggle(self):
        if self.popup is None:
            self.open()
        else:
            self.close()

    def open(self):
        chat = self.chat
        if self.popup is not None or chat.capturing or chat.settings_open() or chat.chat_file_dialog:
            return
        self.visible_models = VISIBLE_MODELS
        if self.inline:
            popup = tk.Frame(self.button.winfo_toplevel(), background=theme.colors.border, padx=1, pady=1)
            self.popup = popup
            self.search.set("")
            self.build()
            self.focus_list()
            self.watch = popup.after(300, self.watch_focus)
            return
        popup = tk.Toplevel(self.button)
        self.popup = popup
        popup.withdraw()
        popup.overrideredirect(True)
        popup.configure(background=theme.colors.border, padx=1, pady=1)
        popup.bind("<Escape>", lambda event: self.close())
        popup.bind("<Button-1>", self.click_outside, add="+")
        self.search.set("")
        self.build()
        popup.deiconify()
        popup.attributes("-topmost", True)
        try:
            popup.wait_visibility()
            popup.grab_set()
        except tk.TclError:
            pass
        self.focus_list()
        self.watch = popup.after(300, self.watch_focus)

    def close(self):
        if self.popup is None:
            return
        if self.watch is not None:
            self.popup.after_cancel(self.watch)
            self.watch = None
        try:
            self.popup.grab_release()
        except tk.TclError:
            pass
        self.popup.destroy()
        self.popup = None
        self.body = None
        if self.chat.root.state() != "withdrawn":
            self.button.focus_set()

    def watch_focus(self):
        # Close when the user moves to another app or the panel window is hidden.
        self.watch = None
        if self.popup is None:
            return
        if self.chat.root.state() == "withdrawn" or self.popup.focus_get() is None:
            self.close()
            return
        self.watch = self.popup.after(300, self.watch_focus)

    def click_anywhere(self, event):
        """Inline panel: a click anywhere outside it (or its button) closes it."""
        if self.popup is None or not isinstance(event.widget, tk.Misc):
            return
        path = str(event.widget)
        if not (path.startswith(str(self.popup)) or path.startswith(str(self.button))):
            self.close()

    def click_outside(self, event):
        popup = self.popup
        x, y = event.x_root, event.y_root
        if not (popup.winfo_rootx() <= x < popup.winfo_rootx() + popup.winfo_width()
                and popup.winfo_rooty() <= y < popup.winfo_rooty() + popup.winfo_height()):
            self.close()

    def build(self):
        colors = theme.colors
        surface = colors.surface
        if self.body is not None:
            self.body.destroy()
        body = tk.Frame(self.popup, background=surface, padx=6, pady=4 if self.inline else 8)
        self.body = body
        body.pack(fill="both", expand=True)

        self.heading(body, "AI AGENT")
        current = self.chat.provider.get()
        for provider in PROVIDER_CHOICES:
            self.provider_row(body, provider, provider == current)

        self.divider(body)
        ready, mode, model, _method = self.state(current)
        self.heading(body, f"MODEL · {current.upper()}")
        self.models_area = tk.Frame(body, background=surface)
        self.models_area.pack(fill="x")
        self.search_entry = None
        if ready and len(self.model_choices()[3]) > SEARCH_AFTER:
            self.search_entry = self.search_field(self.models_area)
        self.list_holder = tk.Frame(self.models_area, background=surface)
        self.list_holder.pack(fill="x")
        self.note_row = tk.Frame(body, background=surface)
        self.note_row.pack(fill="x")
        self.fill_models()

        self.divider(body)
        tk.Checkbutton(body, text="Auto-switch when out of tokens", variable=self.chat.auto_switch,
                       command=self.chat.save_app_preferences, font=(UI_FONT, 9), anchor="w", cursor="hand2",
                       relief="flat", borderwidth=0, highlightthickness=1, padx=6,
                       background=surface, foreground=colors.foreground, selectcolor=colors.field,
                       activebackground=surface, activeforeground=colors.foreground,
                       highlightbackground=surface, highlightcolor=colors.accent).pack(fill="x")
        footer = tk.Frame(body, background=surface)
        footer.pack(fill="x")
        self.action(footer, "Connection settings…", self.open_settings).pack(side="left")
        if ready:
            self.action(footer, "Refresh models", self.refresh_models).pack(side="right")
        self.place()

    def heading(self, parent, text):
        tk.Label(parent, text=text, font=semibold(8), anchor="w", background=theme.colors.surface,
                 foreground=theme.colors.muted).pack(fill="x", padx=8, pady=(0, 2) if self.inline else (2, 4))

    def divider(self, parent):
        tk.Frame(parent, background=theme.colors.border, height=1).pack(fill="x", padx=4,
                                                                          pady=4 if self.inline else 8)

    def action(self, parent, text, command):
        colors = theme.colors
        return tk.Button(parent, text=text, command=command, font=semibold(9), cursor="hand2",
                         relief="flat", borderwidth=0, highlightthickness=1, padx=8,
                         pady=2 if self.inline else 5,
                         background=colors.surface, foreground=colors.accent,
                         activebackground=theme.colors.row_hover, activeforeground=colors.accent,
                         highlightbackground=colors.surface, highlightcolor=colors.accent)

    def provider_row(self, parent, provider, selected):
        colors = theme.colors
        ready, _mode, _model, method = self.state(provider)
        base = theme.colors.selected if selected else colors.surface
        row = tk.Frame(parent, background=base, cursor="hand2", takefocus=1, highlightthickness=1,
                       highlightbackground=base, highlightcolor=colors.accent)
        row.pack(fill="x", pady=1)
        dot = tk.Canvas(row, width=8, height=8, background=base, highlightthickness=0)
        dot.create_oval(0, 0, 8, 8, fill=colors.mint if ready else theme.colors.offline, outline="")
        dot.pack(side="left", padx=(10, 10))
        name = tk.Label(row, text=provider, font=semibold(10), anchor="w", background=base,
                        foreground=colors.foreground)
        name.pack(side="left", pady=2 if self.inline else 6)
        check = tk.Label(row, text="✓" if selected else "", width=2, font=semibold(10), background=base,
                         foreground=colors.accent)
        check.pack(side="right", padx=(0, 6))
        status = tk.Label(row, text=method if ready else "Not connected", font=(UI_FONT, 9),
                          background=base, foreground=colors.muted if ready else colors.warning)
        status.pack(side="right", padx=(8, 4))
        parts = (row, dot, name, check, status)

        def paint(color):
            for widget in parts:
                widget.configure(background=color)

        for widget in parts:
            widget.bind("<Button-1>", lambda event: self.pick_provider(provider))
            if not selected:
                widget.bind("<Enter>", lambda event: paint(theme.colors.row_hover))
                widget.bind("<Leave>", lambda event: paint(base))
        for key in ("<Return>", "<space>"):
            row.bind(key, lambda event: self.pick_provider(provider))

    def model_choices(self):
        """(identifier, loaded models or None, current model, every model to offer)."""
        chat = self.chat
        provider = chat.provider.get()
        _ready, mode, current, _method = self.state(provider)
        identifier = (provider, mode)
        models = chat.catalogs.get(identifier)
        return identifier, models, current, list(dict.fromkeys([*([current] if current else []),
                                                                 *(models or ())]))

    def search_field(self, parent):
        colors = theme.colors
        search = ttk.Entry(parent, textvariable=self.search, font=(UI_FONT, 10), style="Composer.TEntry")
        search.pack(fill="x", padx=6, pady=(0, 6), ipady=3)
        search.bind("<Down>", lambda event: self.listing.focus_set() if self.listing else None)
        search.bind("<Return>", lambda event: self.choose_model(first=True))
        hint = tk.Label(search, text="Search models", font=(UI_FONT, 10), background=colors.field,
                        foreground=colors.muted, cursor="xterm")
        hint.bind("<Button-1>", lambda event: search.focus_set())

        def update_hint(*_args):
            if self.search.get():
                hint.place_forget()
            else:
                hint.place(x=11, rely=0.5, anchor="w")

        trace = self.search.trace_add("write", update_hint)
        search.bind("<Destroy>", lambda event: self.search.trace_remove("write", trace), add="+")
        update_hint()
        return search

    def fill_models(self):
        if self.body is None:
            return
        chat = self.chat
        colors = theme.colors
        surface = colors.surface
        for area in (self.list_holder, self.note_row):
            for child in area.winfo_children():
                child.destroy()
        self.listing = None
        provider = chat.provider.get()
        if not chat.provider_ready(provider):
            self.note(f"Connect {provider} to choose a model.", "Set up", self.open_settings)
            return
        identifier, models, current, everything = self.model_choices()
        if identifier not in chat.catalogs and identifier not in chat.catalog_errors:
            chat.load_model_catalog()
            models = chat.catalogs.get(identifier)
        query = self.search.get().strip().casefold()
        self.model_items = [model for model in everything
                            if not query or query in model_title(model).casefold()]

        if self.model_items:
            frame = tk.Frame(self.list_holder, background=surface)
            frame.pack(fill="x", padx=6)
            listing = tk.Listbox(frame, height=min(self.visible_models, len(self.model_items)),
                                 activestyle="none", exportselection=False, font=(UI_FONT, 10),
                                 background=surface, foreground=colors.foreground,
                                 selectbackground=theme.colors.selected, selectforeground=colors.foreground,
                                 relief="flat", borderwidth=0, highlightthickness=0)
            for model in self.model_items:
                listing.insert("end", "  " + model_title(model))
            if len(self.model_items) > self.visible_models:
                scrollbar = ttk.Scrollbar(frame, command=listing.yview)
                listing.configure(yscrollcommand=scrollbar.set)
                scrollbar.pack(side="right", fill="y")
            listing.pack(side="left", fill="x", expand=True)
            index = self.model_items.index(current) if current in self.model_items else 0
            listing.selection_set(index)
            listing.activate(index)
            listing.see(index)
            listing.bind("<ButtonRelease-1>", lambda event: self.choose_model())
            listing.bind("<Return>", lambda event: self.choose_model())
            self.listing = listing

        if identifier in chat.catalog_errors:
            self.note("Couldn't load the model list.", "Retry", self.refresh_models)
        elif models is None:
            self.note("Loading models…")
        elif query and not self.model_items:
            self.note("No models match your search.")
        if self.popup is not None and (self.inline or self.popup.winfo_viewable()):
            self.place()

    def note(self, text, action=None, command=None):
        colors = theme.colors
        tk.Label(self.note_row, text=text, font=(UI_FONT, 9), anchor="w", background=colors.surface,
                 foreground=colors.muted).pack(side="left", padx=8, pady=4)
        if action:
            self.action(self.note_row, action, command).pack(side="right")

    def focus_list(self):
        if self.popup is None:
            return
        target = self.search_entry or self.listing
        try:
            (target or self.popup).focus_force()
        except tk.TclError:
            pass

    def place_inline(self):
        """Fit the panel inside the window, showing fewer model rows if space is short."""
        popup, button = self.popup, self.button
        window = button.winfo_toplevel()
        popup.update_idletasks()
        width = min(max(button.winfo_width(), 340), window.winfo_width() - 8)
        top = button.winfo_rooty() - window.winfo_rooty() + button.winfo_height() + 4
        room = window.winfo_height() - top - 6
        height = popup.winfo_reqheight()
        if height > room and self.listing is not None:
            rows = int(self.listing.cget("height"))
            row = max(1, self.listing.winfo_reqheight() // max(1, rows))
            fit = max(3, rows - -(-(height - room) // row))
            if fit < self.visible_models and fit < rows:
                self.visible_models = fit
                self.fill_models()  # rebuilds the list shorter, then places again
                return
        x = button.winfo_rootx() - window.winfo_rootx()
        x = max(4, min(x, window.winfo_width() - width - 4))
        y = max(4, min(top, window.winfo_height() - height - 4))
        popup.place(x=x, y=y, width=width)
        popup.lift()

    def place(self):
        if self.inline:
            self.place_inline()
            return
        popup = self.popup
        popup.update_idletasks()
        button = self.button
        width = max(button.winfo_width(), 340)
        height = popup.winfo_reqheight()
        x = button.winfo_rootx()
        y = button.winfo_rooty() + button.winfo_height() + 4
        screen_bottom = popup.winfo_screenheight()
        if y + height > screen_bottom and button.winfo_rooty() - height - 4 >= 0:
            y = button.winfo_rooty() - height - 4
        x = max(0, min(x, popup.winfo_screenwidth() - width))
        popup.geometry(f"{width}x{height}+{x}+{y}")

    # Actions

    def pick_provider(self, provider):
        chat = self.chat
        if not chat.provider_ready(provider):
            self.close()
            chat.provider.set(provider)
            chat.open_settings()
            return
        self.search.set("")
        chat.provider.set(provider)
        chat.on_provider_selected()
        self.refresh()
        self.focus_list()

    def choose_model(self, first=False):
        if self.listing is None or not self.model_items:
            return "break"
        selected = self.listing.curselection()
        index = 0 if first or not selected else selected[0]
        model = self.model_items[index]
        self.close()
        self.chat.select_model(model)
        return "break"

    def refresh_models(self):
        self.chat.load_model_catalog()
        self.fill_models()
        self.place()

    def open_settings(self):
        self.close()
        self.chat.open_settings()
