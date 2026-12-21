"""Provider preferences and their secure storage (Credential Manager or the system keyring)."""

import json
import re
import threading
import time
import tkinter as tk
from tkinter import ttk

import theme
from api_context import DEFAULT_CONTEXT_BUDGET, MAX_CONTEXT_BUDGET, MIN_CONTEXT_BUDGET, RESPONSE_RESERVE
from credentials import STORE_NAME, describe_error, read_secret, write_secret
from desktop import IS_WAYLAND, UI_FONT, PlatformError, semibold
from inline_menu import InlineDropdown
from vision_agents import ACCOUNT, API_KEY, AUTOMATIC_MODEL, PROVIDER_CHOICES, compatible_base, list_models
from window_chrome import modal_grab, set_tool_window, use_native_caption


def read_record(name):
    blob = read_secret(name)
    return None if blob is None else json.loads(blob)


def load_preferences(provider):
    saved = read_record(f"Providers/{provider}")
    if saved:
        return supported_preferences(provider, saved)

    # Import existing key and model choices from the earlier provider labels.
    connections = {}
    for mode, backend in PROVIDER_CHOICES[provider].items():
        if provider not in ("OpenAI", "Gemini"):
            continue
        saved = read_record("Gemini" if backend == "Gemini API" else backend)
        if saved and saved.get("model"):
            connections[mode] = {"model": saved["model"]}
            if mode == API_KEY and saved.get("key"):
                connections[mode]["key"] = saved["key"]
    if connections:
        return {"mode": API_KEY if API_KEY in connections else ACCOUNT, "connections": connections}
    return None


def supported_preferences(provider, saved):
    """Drop connections this version no longer offers."""
    modes = PROVIDER_CHOICES[provider]
    connections = {mode: connection for mode, connection in saved.get("connections", {}).items() if mode in modes}
    if not connections:
        return None
    mode = saved.get("mode") if saved.get("mode") in connections else next(iter(connections))
    return {**saved, "mode": mode, "connections": connections}


def save_preferences(provider, preferences):
    write_secret(f"Providers/{provider}", json.dumps(preferences), provider)


KEY_PAGES = {
    "OpenAI": "https://platform.openai.com/api-keys",
    "Gemini": "https://aistudio.google.com/apikey",
    "Claude": "https://platform.claude.com/settings/keys",
    "Kimi": "https://platform.moonshot.ai/console/api-keys",
    "DeepSeek": "https://platform.deepseek.com/api_keys",
}
MODE_TITLES = {ACCOUNT: "Account sign-in", API_KEY: "API key"}
# (account, CLI, sign-in button) for each provider's Account sign-in mode.
ACCOUNT_SIGN_IN = {
    "OpenAI": ("OpenAI account", "Codex", "Sign in with ChatGPT"),
    "Gemini": ("Gemini account", "Antigravity", "Sign in with Antigravity"),
    "Claude": ("Claude account", "Claude Code", "Sign in with Claude"),
    "OpenCode": ("connected providers", "OpenCode", "OpenCode sign-in"),
}
# Gemini's API-key tab is where Google sign-in lives, so it leads and is named for it.
GEMINI_TITLES = {API_KEY: "Google sign-in", ACCOUNT: "Antigravity app"}
# Google AI Studio keys; the Google sign-in flow picks one up from the clipboard.
GEMINI_KEY = re.compile(r"AIza[0-9A-Za-z_\-]{30,60}")
STATUS_COLORS = {"info": "muted", "success": "mint", "error": "warning"}


class ProviderSettings:
    def __init__(self, root, selected_provider, profiles, events, on_saved):
        self.profiles = profiles
        self.events = events
        self.on_saved = on_saved
        self.verified = None
        self.loading = False
        self.key_watch = None
        self.watch_deadline = 0
        self.google_pending = False
        self.cancel = threading.Event()
        self.window = tk.Toplevel(root, background=theme.colors.background)
        self.window.title("AI settings")
        self.window.transient(root)
        set_tool_window(self.window)
        use_native_caption(self.window)
        self.window.resizable(False, False)
        self.window.protocol("WM_DELETE_WINDOW", self.close)
        self.window.bind("<Escape>", lambda event: self.close())

        self.provider = tk.StringVar(value=selected_provider)
        self.mode = tk.StringVar()
        self.key = tk.StringVar()
        self.base_url = tk.StringVar()
        self.model = tk.StringVar()
        self.context_budget = tk.StringVar(value=str(DEFAULT_CONTEXT_BUDGET))
        self.status = tk.StringVar()

        body = tk.Frame(self.window, background=theme.colors.background)
        body.pack(fill="both", expand=True)
        self.sidebar = tk.Frame(body, background=theme.colors.surface, padx=8, pady=12, width=170)
        self.sidebar.pack(side="left", fill="y")
        self.sidebar.pack_propagate(False)
        tk.Label(self.sidebar, text="PROVIDERS", font=semibold(8), anchor="w", background=theme.colors.surface,
                 foreground=theme.colors.muted).pack(fill="x", padx=8, pady=(0, 6))
        self.provider_rows = {}
        for provider in PROVIDER_CHOICES:
            self.provider_rows[provider] = self.sidebar_row(provider)

        panel = ttk.Frame(body, padding=(20, 16, 20, 12))
        panel.pack(side="left", fill="both", expand=True)
        ttk.Frame(panel, width=360, height=0).pack()  # Keeps the form a steady width.
        self.title_label = tk.Label(panel, font=semibold(14), anchor="w", background=theme.colors.background,
                                    foreground=theme.colors.foreground)
        self.title_label.pack(fill="x")
        summary = tk.Frame(panel, background=theme.colors.background)
        summary.pack(fill="x", pady=(2, 14))
        self.summary_dot = tk.Canvas(summary, width=8, height=8, background=theme.colors.background, highlightthickness=0)
        self.summary_mark = self.summary_dot.create_oval(0, 0, 8, 8, fill=theme.colors.offline, outline="")
        self.summary_dot.pack(side="left", padx=(1, 7))
        self.summary_label = tk.Label(summary, font=(UI_FONT, 9), anchor="w", background=theme.colors.background,
                                      foreground=theme.colors.muted)
        self.summary_label.pack(side="left", fill="x")

        self.mode_form = ttk.Frame(panel)
        self.field_label(self.mode_form, "CONNECTION")
        segments = tk.Frame(self.mode_form, background=theme.colors.border, padx=1, pady=1)
        segments.pack(fill="x", pady=(0, 12))
        self.mode_buttons = {}
        for mode in (ACCOUNT, API_KEY):
            button = tk.Button(segments, text=MODE_TITLES[mode], font=semibold(9), relief="flat",
                               borderwidth=0, highlightthickness=0, cursor="hand2", pady=6,
                               command=lambda mode=mode: self.pick_mode(mode))
            button.pack(side="left", fill="x", expand=True)
            self.mode_buttons[mode] = button

        self.url_form = ttk.Frame(panel)
        self.field_label(self.url_form, "BASE URL")
        self.url_entry = ttk.Entry(self.url_form, textvariable=self.base_url)
        self.url_entry.pack(fill="x", pady=(0, 3))
        ttk.Label(self.url_form, text="Any OpenAI-compatible server. HTTPS, or HTTP on this computer.",
                  style="Muted.TLabel", wraplength=340, justify="left").pack(anchor="w", pady=(0, 10))

        self.key_form = ttk.Frame(panel)
        self.key_label = self.field_label(self.key_form, "API KEY")
        key_row = ttk.Frame(self.key_form)
        key_row.pack(fill="x")
        self.key_entry = ttk.Entry(key_row, textvariable=self.key, show="•")
        self.key_entry.pack(side="left", fill="x", expand=True)
        self.reveal_button = ttk.Button(key_row, text="Show", width=5, style="Quiet.TButton",
                                        command=self.toggle_key)
        self.reveal_button.pack(side="left", padx=(6, 0))
        key_help = ttk.Frame(self.key_form)
        key_help.pack(fill="x", pady=(3, 10))
        self.key_hint = ttk.Label(key_help, style="Muted.TLabel")
        self.key_hint.pack(side="left")
        self.key_link = tk.Label(key_help, text="Get a key ↗", font=(UI_FONT, 9), cursor="hand2",
                                 background=theme.colors.background, foreground=theme.colors.accent)
        self.key_link.bind("<Button-1>", lambda event: self.open_key_page())

        self.account_form = ttk.Frame(panel)
        self.account_hint = ttk.Label(self.account_form, style="Muted.TLabel", wraplength=340, justify="left")
        self.account_hint.pack(anchor="w", pady=(0, 8))

        self.provider_actions = ttk.Frame(panel)
        self.provider_actions.pack(fill="x", pady=(0, 14))
        self.load_button = ttk.Button(self.provider_actions, text="Load models", command=self.fetch_models)
        self.load_button.pack(side="left")
        self.login_button = ttk.Button(self.provider_actions, style="Accent.TButton",
                                       command=lambda: self.fetch_models(connect=True))

        self.model_form = ttk.Frame(panel)
        self.model_form.pack(fill="x")
        self.field_label(self.model_form, "MODEL")
        self.model_box = ttk.Combobox(self.model_form, textvariable=self.model)
        self.model_box.pack(fill="x", pady=(0, 10))
        if IS_WAYLAND:
            # The stock dropdown is a popup window GNOME can cover; list the models in here.
            self.model_dropdown = InlineDropdown(self.model_box)
        self.budget_form = ttk.Frame(panel)
        ttk.Label(self.budget_form, text="Context budget").pack(side="left")
        ttk.Label(self.budget_form, text="tokens", style="Muted.TLabel").pack(side="right", padx=(6, 0))
        ttk.Entry(self.budget_form, textvariable=self.context_budget, width=9, justify="right").pack(side="right")
        self.status_label = tk.Label(panel, textvariable=self.status, font=(UI_FONT, 9), anchor="w",
                                     justify="left", wraplength=340, background=theme.colors.background, foreground=theme.colors.muted)
        self.status_label.pack(anchor="w", fill="x", pady=(2, 0))

        footer = tk.Frame(self.window, background=theme.colors.surface, padx=16, pady=10)
        footer.pack(fill="x")
        tk.Frame(self.window, background=theme.colors.border, height=1).pack(fill="x", before=footer)
        self.remove_button = ttk.Button(footer, style="Quiet.TButton", command=self.remove)
        self.remove_button.pack(side="left")
        self.save_button = ttk.Button(footer, text="Save", style="Accent.TButton", command=self.save)
        self.save_button.pack(side="right")
        ttk.Button(footer, text="Cancel", style="Quiet.TButton", command=self.close).pack(side="right", padx=(0, 8))
        self.window.bind("<Return>", lambda event: self.save() if self.window.focus_get() is not self.model_box else None)
        self.key.trace_add("write", self.input_changed)
        self.base_url.trace_add("write", self.input_changed)
        self.model.trace_add("write", self.update_save_button)
        self.model.trace_add("write", self.update_budget)
        self.change_provider()

        self.window.update_idletasks()
        x = root.winfo_rootx() + (root.winfo_width() - self.window.winfo_reqwidth()) // 2
        y = max(0, root.winfo_rooty() + root.winfo_height() - self.window.winfo_reqheight())
        x = max(0, min(x, self.window.winfo_screenwidth() - self.window.winfo_reqwidth()))
        self.window.geometry(f"+{x}+{y}")
        modal_grab(self.window)
        (self.key_entry if self.mode.get() == API_KEY else self.provider_rows[self.provider.get()][0]).focus_set()

    # Layout helpers

    def field_label(self, parent, text):
        label = tk.Label(parent, text=text, font=semibold(8), anchor="w", background=theme.colors.background,
                         foreground=theme.colors.muted)
        label.pack(fill="x", pady=(0, 4))
        return label

    def sidebar_row(self, provider):
        row = tk.Frame(self.sidebar, cursor="hand2", takefocus=1, highlightthickness=1,
                       highlightcolor=theme.colors.accent)
        row.pack(fill="x", pady=1)
        dot = tk.Canvas(row, width=8, height=8, highlightthickness=0)
        mark = dot.create_oval(0, 0, 8, 8, outline="")
        dot.pack(side="left", padx=(8, 9))
        name = tk.Label(row, text=provider, font=semibold(10), anchor="w")
        name.pack(side="left", fill="x", expand=True, pady=7)
        parts = (row, dot, name)
        for widget in parts:
            widget.bind("<Button-1>", lambda event: self.pick_provider(provider))
            widget.bind("<Enter>", lambda event: self.paint_row(provider, hover=True))
            widget.bind("<Leave>", lambda event: self.paint_row(provider))
        for key in ("<Return>", "<space>"):
            row.bind(key, lambda event: self.pick_provider(provider) or "break")
        row.bind("<Up>", lambda event: self.step_provider(provider, -1))
        row.bind("<Down>", lambda event: self.step_provider(provider, 1))
        return row, dot, mark, name

    def provider_saved(self, provider):
        profile = self.profiles.get(provider, {})
        return any(connection.get("model") for connection in profile.get("connections", {}).values())

    def paint_row(self, provider, hover=False):
        row, dot, mark, name = self.provider_rows[provider]
        selected = provider == self.provider.get()
        color = theme.colors.selected if selected else theme.colors.row_hover if hover and not self.loading else theme.colors.surface
        for widget in (row, dot, name):
            widget.configure(background=color)
        row.configure(highlightbackground=color)
        name.configure(foreground=theme.colors.foreground if selected or not self.loading else theme.colors.muted)
        dot.itemconfigure(mark, fill=theme.colors.mint if self.provider_saved(provider) else theme.colors.offline)

    def paint_sidebar(self):
        for provider in self.provider_rows:
            self.paint_row(provider)

    def paint_modes(self):
        for mode, button in self.mode_buttons.items():
            selected = mode == self.mode.get()
            titles = GEMINI_TITLES if self.provider.get() == "Gemini" else MODE_TITLES
            button.configure(text=titles[mode], background=theme.colors.accent if selected else theme.colors.field,
                             foreground=theme.colors.on_accent if selected else theme.colors.foreground,
                             activebackground=theme.colors.accent_hover if selected else theme.colors.row_hover,
                             activeforeground=theme.colors.on_accent if selected else theme.colors.foreground,
                             state="disabled" if self.loading else "normal",
                             disabledforeground=theme.colors.on_accent if selected else theme.colors.muted)

    def update_summary(self):
        provider = self.provider.get()
        self.title_label.configure(text=provider)
        profile = self.profiles.get(provider, {})
        connection = profile.get("connections", {}).get(profile.get("mode"), {})
        if connection.get("model"):
            model = "Automatic" if connection["model"] == AUTOMATIC_MODEL else connection["model"]
            text = f"Connected · {MODE_TITLES.get(profile['mode'], profile['mode'])} · {model}"
            self.summary_dot.itemconfigure(self.summary_mark, fill=theme.colors.mint)
        else:
            text = "Not set up yet"
            self.summary_dot.itemconfigure(self.summary_mark, fill=theme.colors.offline)
        self.summary_label.configure(text=text)

    def set_status(self, text, kind="info"):
        self.status.set(text)
        self.status_label.configure(foreground=getattr(theme.colors, STATUS_COLORS[kind]))

    # Choices

    def pick_provider(self, provider):
        if self.loading or provider == self.provider.get():
            return
        self.provider.set(provider)
        self.change_provider()
        self.provider_rows[provider][0].focus_set()
        self.window.update_idletasks()
        self.window.geometry("")  # Fit the new form; fields differ between providers.

    def step_provider(self, provider, step):
        names = list(PROVIDER_CHOICES)
        target = names[(names.index(provider) + step) % len(names)]
        self.pick_provider(target)
        return "break"

    def pick_mode(self, mode):
        if self.loading or mode == self.mode.get():
            return
        self.mode.set(mode)
        self.change_mode()

    def toggle_key(self):
        hidden = self.key_entry.cget("show") != ""
        self.key_entry.configure(show="" if hidden else "•")
        self.reveal_button.configure(text="Hide" if hidden else "Show")

    def open_key_page(self):
        page = KEY_PAGES.get(self.provider.get())
        if page:
            import webbrowser
            webbrowser.open(page)

    def saved_connection(self):
        return self.profiles.get(self.provider.get(), {}).get("connections", {}).get(self.mode.get(), {})

    def update_budget(self, *_args):
        budgets = self.saved_connection().get("context_budgets", {})
        self.context_budget.set(str(budgets.get(self.model.get(), DEFAULT_CONTEXT_BUDGET)))

    def change_provider(self, _event=None):
        provider = self.provider.get()
        modes = tuple(PROVIDER_CHOICES[provider])
        if len(modes) > 1:
            self.mode_form.pack(fill="x", before=self.provider_actions)
        else:
            self.mode_form.pack_forget()
        first = API_KEY if provider == "Gemini" else modes[0]  # Google sign-in, no Antigravity needed
        order = (API_KEY, ACCOUNT) if provider == "Gemini" else (ACCOUNT, API_KEY)
        for mode in order:
            self.mode_buttons[mode].pack_forget()
        for mode in order:
            self.mode_buttons[mode].pack(side="left", fill="x", expand=True)
        self.mode.set(self.profiles.get(provider, {}).get("mode", first))
        self.paint_sidebar()
        self.update_summary()
        self.change_mode()

    def change_mode(self, _event=None):
        provider = self.provider.get()
        mode = self.mode.get()
        saved = self.saved_connection()
        self.stop_key_watch()
        self.key.set("")
        self.base_url.set(saved.get("base_url", ""))
        self.model.set(saved.get("model", ""))
        self.remove_button.configure(text="Remove key" if mode == API_KEY else "Reset model")
        self.remove_button.state(["!disabled"] if saved else ["disabled"])
        self.paint_modes()
        self.login_button.pack_forget()
        self.load_button.pack_forget()
        for form in (self.key_form, self.url_form, self.account_form):
            form.pack_forget()
        self.key_entry.configure(show="•")
        self.reveal_button.configure(text="Show")
        custom = provider == "Custom API"
        self.model_box.configure(state="normal" if custom else "readonly")
        if mode == API_KEY:
            self.budget_form.pack(fill="x", before=self.status_label, pady=(0, 10))
            if custom:
                self.url_form.pack(fill="x", before=self.provider_actions)
            self.key_label.configure(text="API KEY (IF REQUIRED)" if custom else
                                     "API KEY · FILLED IN FOR YOU" if provider == "Gemini" else "API KEY")
            self.key_form.pack(fill="x", before=self.provider_actions)
            self.key_hint.configure(text="Saved key kept unless you paste a new one." if saved.get("key") else
                                    "Stored securely in " + STORE_NAME + ".")
            if provider in KEY_PAGES:
                self.key_link.pack(side="right")
            else:
                self.key_link.pack_forget()
            if provider == "Gemini":
                self.login_button.configure(text="Sign in with Google", command=self.sign_in_google)
                self.login_button.pack(side="left")
                self.load_button.pack(side="left", padx=(8, 0))
                self.key_link.pack_forget()
                self.set_status("Load models to change the model." if saved.get("key") else
                                "Click Sign in with Google. No app to install.")
            else:
                self.load_button.pack(side="left")
                self.set_status("Load models, or type a model ID." if custom else
                                ("Load models to change the model." if saved.get("key") else
                                 "Paste your API key, then load models."))
        else:
            self.budget_form.pack_forget()
            account, tool, label = ACCOUNT_SIGN_IN[provider]
            self.account_hint.configure(text=f"Uses your {account} through the {tool} CLI on this computer. " +
                                        ("A console window opens to connect one." if provider == "OpenCode" else
                                         "Your browser opens if you need to sign in."))
            self.account_form.pack(fill="x", before=self.provider_actions)
            self.login_button.configure(text=label, command=lambda: self.fetch_models(connect=True))
            self.login_button.pack(side="left")
            self.load_button.pack(side="left", padx=(8, 0))
            checks = provider in ("Gemini", "Claude")
            self.set_status("Checking your existing sign-in…" if checks else
                            "Sign in, or load models if you already have.")
            if checks:
                self.fetch_models()
        self.update_save_button()

    def input_changed(self, *_args):
        self.verified = None
        self.model_box.configure(values=())
        if self.provider.get() != "Custom API":
            self.model.set("")
        self.update_save_button()

    def update_save_button(self, *_args):
        manual_model = self.provider.get() == "Custom API" and self.base_url.get().strip()
        ready = not self.loading and self.model.get().strip() and (self.verified is not None or manual_model)
        self.save_button.state(["!disabled"] if ready else ["disabled"])

    def connection_input(self):
        provider = self.provider.get()
        if self.mode.get() == ACCOUNT:
            return "", ""
        saved = self.saved_connection()
        url = self.base_url.get().strip()
        key = self.key.get().strip()
        if not key and (provider != "Custom API" or url == saved.get("base_url", "")):
            key = saved.get("key", "")
        if provider == "Custom API":
            url = compatible_base(provider, url)
        elif not key:
            raise RuntimeError("Enter an API key first.")
        return key, url

    def set_loading(self, loading):
        self.loading = loading
        for control in (self.key_entry, self.url_entry, self.reveal_button,
                        self.load_button, self.login_button, self.model_box):
            control.state(["disabled"] if loading else ["!disabled"])
        self.paint_sidebar()
        self.paint_modes()
        self.remove_button.state(["!disabled"] if not loading and self.saved_connection() else ["disabled"])
        self.update_save_button()

    def fetch_models(self, *, connect=False):
        if self.loading:
            return
        provider = self.provider.get()
        backend = PROVIDER_CHOICES[provider][self.mode.get()]
        try:
            key, url = self.connection_input()
        except RuntimeError as problem:
            self.set_status(str(problem), "error")
            return
        self.verified = None
        self.set_loading(True)
        self.set_status("Checking your existing sign-in. Complete the browser prompt if it opens."
                        if connect else f"Loading models from {provider}…")

        def fetch():
            try:
                models = list_models(backend, key, base_url=url, connect=connect, cancel=self.cancel)
            except Exception as problem:
                message = str(problem)
                self.events.put((self.models_loaded, (None, (), message.replace(key, "[key]") if key else message)))
            else:
                self.events.put((self.models_loaded, ((key, url), models, "")))

        threading.Thread(target=fetch, daemon=True).start()

    def models_loaded(self, connection, models, message):
        if not self.window.winfo_exists():
            return
        self.verified = connection if models else None
        self.model_box.configure(values=models)
        saved_model = self.saved_connection().get("model", "")
        if self.provider.get() != "Custom API":
            self.model.set(saved_model if saved_model in models else models[0] if self.mode.get() == ACCOUNT and models else "")
        self.set_loading(False)
        google, self.google_pending = self.google_pending, False
        if google and models and not message:
            # Newest numbered Flash: free, quick, and reads screenshots.
            flash = [name for name in models if re.fullmatch(r"gemini-[\d.]+-flash", name)]
            self.model.set(self.model.get() or (flash or models)[0])
            self.save()
            return
        if message and "was not found" in message and self.provider.get() == "Gemini":
            self.set_status("Antigravity isn't installed. Use the Google sign-in tab instead; it needs no app.")
        elif message:
            self.set_status(message, "error")
        elif models:
            self.set_status(f"Connected · {len(models)} models. Choose one, then save.", "success")
        else:
            self.set_status("The provider returned no matching chat models.", "error")

    def save(self):
        provider = self.provider.get()
        model = self.model.get().strip()
        if not model or self.loading:
            return
        try:
            if provider == "Custom API":
                key, url = self.connection_input()
            elif self.verified is not None and model in self.model_box["values"]:
                key, url = self.verified
            else:
                return
        except RuntimeError as problem:
            self.set_status(str(problem), "error")
            return
        connection = {"model": model}
        if self.mode.get() == API_KEY:
            try:
                budget = int(self.context_budget.get())
            except ValueError:
                budget = 0
            if not MIN_CONTEXT_BUDGET <= budget <= MAX_CONTEXT_BUDGET:
                self.set_status(f"Enter {MIN_CONTEXT_BUDGET:,}–{MAX_CONTEXT_BUDGET:,} tokens. "
                                f"{RESPONSE_RESERVE:,} are reserved for the reply.", "error")
                return
            connection["context_budgets"] = {**self.saved_connection().get("context_budgets", {}), model: budget}
        if key:
            connection["key"] = key
        if url:
            connection["base_url"] = url
        connections = dict(self.profiles.get(provider, {}).get("connections", {}))
        connections[self.mode.get()] = connection
        if self.persist(connections, self.mode.get(), activate=True):
            self.close()

    def remove(self):
        provider = self.provider.get()
        connections = dict(self.profiles.get(provider, {}).get("connections", {}))
        connections.pop(self.mode.get(), None)
        active = self.profiles.get(provider, {}).get("mode", self.mode.get())
        if active not in connections:
            active = next(iter(PROVIDER_CHOICES[provider]))
        if self.persist(connections, active, activate=False):
            self.paint_sidebar()
            self.update_summary()
            self.change_mode()

    def persist(self, connections, active, *, activate):
        provider = self.provider.get()
        preferences = {"mode": active, "connections": connections}
        try:
            save_preferences(provider, preferences)
        except (PlatformError, TypeError) as problem:
            reason = describe_error(problem) if isinstance(problem, PlatformError) else ""
            self.set_status(f"Could not save to {STORE_NAME}{reason}.", "error")
            return False
        self.on_saved(provider, preferences, activate, self.model_box["values"] if activate else ())
        return True

    def close(self):
        self.cancel.set()
        self.stop_key_watch()
        self.window.destroy()

    # Google sign-in for Gemini: AI Studio issues the key, the clipboard brings it back.

    def sign_in_google(self):
        if self.loading:
            return
        self.stop_key_watch()
        self.open_key_page()
        self.set_status("In the browser: sign in with Google, click Create API key, then Copy. "
                        "SurMuy fills it in by itself.")
        self.watch_deadline = time.monotonic() + 600
        self.watch_clipboard()

    def watch_clipboard(self):
        self.key_watch = None
        if not self.window.winfo_exists() or self.provider.get() != "Gemini" or self.mode.get() != API_KEY:
            return
        try:
            text = self.window.clipboard_get().strip()
        except tk.TclError:
            text = ""
        if GEMINI_KEY.fullmatch(text) and not self.loading:
            self.key.set(text)
            self.google_pending = True
            self.set_status("Got your key. Connecting…")
            self.fetch_models()
            return
        if time.monotonic() < self.watch_deadline:
            self.key_watch = self.window.after(700, self.watch_clipboard)
        else:
            self.set_status("Stopped waiting for a key. Click Sign in with Google to try again.", "error")

    def stop_key_watch(self):
        if self.key_watch is not None:
            self.window.after_cancel(self.key_watch)
            self.key_watch = None
