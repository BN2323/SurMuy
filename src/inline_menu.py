"""Draw a tk.Menu inside its own window instead of as a popup window.

On GNOME Wayland a Tk popup menu is a window the compositor does not manage:
it takes the keyboard focus, GNOME hands focus to another app and raises it over
SurMuy, and the menu is left floating alone. Drawn inside the window, nothing can
cover it. The tk.Menu stays the single definition of the items; this only reads
its entries and calls menu.invoke(), so commands, check marks and radio choices
behave exactly as before.
"""

import tkinter as tk

from desktop import UI_FONT


class InlineMenu:
    open = None  # the one menu showing, if any

    def __init__(self, button, menu, colors):
        self.button = button
        self.menu = menu
        self.colors = colors
        self.root = button.winfo_toplevel()
        self.frame = None
        self.rows = []
        self.active = -1
        for sequence in ("<ButtonPress-1>", "<KeyPress-space>", "<KeyPress-Return>", "<KeyPress-Down>"):
            button.bind(sequence, self.toggle)
        if not getattr(self.root, "_inline_menu_watch", False):
            self.root._inline_menu_watch = True
            self.root.bind_all("<ButtonPress>", InlineMenu.click_anywhere, add="+")
            self.root.bind("<Unmap>", lambda event: InlineMenu.close_open(), add="+")

    # Opening and closing

    def toggle(self, _event=None):
        if InlineMenu.open is self:
            self.close()
        else:
            InlineMenu.close_open()
            self.show(self.menu)
        return "break"

    @staticmethod
    def close_open():
        if InlineMenu.open is not None:
            InlineMenu.open.close()
            return True
        return False

    @staticmethod
    def click_anywhere(event):
        current = InlineMenu.open
        if current is None or not isinstance(event.widget, tk.Misc):
            return
        path = str(event.widget)
        if not (path.startswith(str(current.frame)) or path.startswith(str(current.button))):
            current.close()

    def close(self):
        if self.frame is not None:
            self.frame.destroy()
            self.frame = None
        if InlineMenu.open is self:
            InlineMenu.open = None
        try:
            self.button.state(["!pressed"])
        except (AttributeError, tk.TclError):
            pass

    # Drawing

    def show(self, menu, parent=None):
        if self.frame is not None:
            self.frame.destroy()
        postcommand = str(menu.cget("postcommand"))
        if postcommand:
            self.root.tk.eval(postcommand)
        c = self.colors
        self.frame = tk.Frame(self.root, background=c["field"], highlightthickness=1,
                              highlightbackground=c["border"], takefocus=True)
        self.rows = []
        self.active = -1
        if parent is not None:
            self.add_row("‹  Back", "", lambda: self.show(parent), indicator="")
            self.add_separator()
        last = menu.index("end")
        for index in range(0 if last is None else last + 1):
            kind = menu.type(index)
            if kind == "separator":
                self.add_separator()
                continue
            if kind not in ("command", "checkbutton", "radiobutton", "cascade"):
                continue
            label = str(menu.entrycget(index, "label"))
            accelerator = str(menu.entrycget(index, "accelerator"))
            enabled = str(menu.entrycget(index, "state")) != "disabled"
            indicator = ""
            if kind in ("checkbutton", "radiobutton"):
                variable = str(menu.entrycget(index, "variable"))
                wanted = str(menu.entrycget(index, "onvalue" if kind == "checkbutton" else "value"))
                try:
                    current = str(self.root.tk.call("set", variable))
                except tk.TclError:
                    current = ""
                indicator = "✓" if current == wanted else ""
            if kind == "cascade":
                submenu = self.root.nametowidget(str(menu.entrycget(index, "menu")))
                action = (lambda sub=submenu: self.show(sub, menu))
                accelerator = "›"
            else:
                action = (lambda index=index, menu=menu: self.run(menu, index))
            self.add_row(label, accelerator, action if enabled else None, indicator=indicator)
        self.frame.bind("<Escape>", self.escape)
        self.frame.bind("<Up>", lambda event: self.move(-1))
        self.frame.bind("<Down>", lambda event: self.move(1))
        self.frame.bind("<Return>", self.activate)
        self.frame.bind("<Left>", lambda event: parent is not None and self.show(parent) or "break")
        self.place()
        InlineMenu.open = self
        self.frame.focus_set()

    def add_separator(self):
        tk.Frame(self.frame, height=1, background=self.colors["border"]).pack(fill="x", padx=6, pady=4)

    def add_row(self, label, accelerator, action, *, indicator):
        c = self.colors
        row = tk.Frame(self.frame, background=c["field"], cursor="hand2" if action else "")
        foreground = c["foreground"] if action else c["muted"]
        parts = [tk.Label(row, text=indicator, width=2, background=c["field"], foreground=c["accent"],
                          font=(UI_FONT, 10)),
                 tk.Label(row, text=label, anchor="w", background=c["field"], foreground=foreground,
                          font=(UI_FONT, 10)),
                 tk.Label(row, text=accelerator, anchor="e", background=c["field"], foreground=c["muted"],
                          font=(UI_FONT, 9))]
        parts[0].pack(side="left", padx=(4, 0))
        parts[1].pack(side="left", fill="x", expand=True, padx=(0, 18))
        parts[2].pack(side="right", padx=(0, 10))
        row.pack(fill="x", ipady=3)
        index = len(self.rows)
        self.rows.append((row, parts, action))
        if action is None:
            return
        for widget in (row, *parts):
            widget.bind("<Enter>", lambda event, index=index: self.highlight(index))
            widget.bind("<ButtonRelease-1>", lambda event, action=action: self.after_click(action))

    def place(self):
        self.frame.update_idletasks()
        width = self.frame.winfo_reqwidth()
        height = self.frame.winfo_reqheight()
        x = self.button.winfo_rootx() - self.root.winfo_rootx()
        y = self.button.winfo_rooty() - self.root.winfo_rooty() + self.button.winfo_height() + 2
        x = max(4, min(x, self.root.winfo_width() - width - 4))
        y = max(4, min(y, self.root.winfo_height() - height - 4))
        self.frame.place(x=x, y=y)
        self.frame.lift()

    # Choosing

    def highlight(self, index):
        c = self.colors
        for number, (row, parts, action) in enumerate(self.rows):
            color = c["selected"] if number == index else c["field"]
            for widget in (row, *parts):
                widget.configure(background=color)
        self.active = index

    def move(self, step):
        choices = [number for number, (_row, _parts, action) in enumerate(self.rows) if action]
        if not choices:
            return "break"
        position = choices.index(self.active) + step if self.active in choices else (0 if step > 0 else -1)
        self.highlight(choices[position % len(choices)])
        return "break"

    def activate(self, _event=None):
        if 0 <= self.active < len(self.rows) and self.rows[self.active][2]:
            self.after_click(self.rows[self.active][2])
        return "break"

    def after_click(self, action):
        # Let the click finish before the rows it came from are destroyed.
        self.root.after_idle(action)

    def run(self, menu, index):
        self.close()
        menu.invoke(index)

    def escape(self, _event=None):
        self.close()
        self.button.focus_set()
        return "break"


class InlineDropdown:
    """A ttk.Combobox whose list opens inside its window (same Wayland reason as InlineMenu).

    Typing still works in an editable combobox; only the list is replaced.
    """

    def __init__(self, combobox, colors, rows=10):
        self.box = combobox
        self.colors = colors
        self.rows = rows
        self.window = combobox.winfo_toplevel()
        self.frame = None
        self.listing = None
        combobox.bind("<ButtonPress-1>", self.press)
        combobox.bind("<KeyPress-Down>", self.open)
        combobox.bind("<Alt-Down>", self.open)
        self.window.bind_all("<ButtonPress>", self.click_anywhere, add="+")

    def press(self, event):
        if self.frame is not None:
            self.close()
            return "break"
        if "disabled" in self.box.state():
            return "break"
        editable = str(self.box.cget("state")) == "normal"
        if editable and "arrow" not in str(self.box.identify(event.x, event.y)):
            return None  # clicking the text of an editable box places the cursor as usual
        return self.open()

    def open(self, _event=None):
        if self.frame is not None or "disabled" in self.box.state():
            return "break"
        values = list(self.box.cget("values") or ())
        if not values:
            return "break"
        c = self.colors
        self.frame = tk.Frame(self.window, background=c["border"], padx=1, pady=1)
        holder = tk.Frame(self.frame, background=c["field"])
        holder.pack(fill="both", expand=True)
        listing = tk.Listbox(holder, activestyle="none", exportselection=False, font=(UI_FONT, 10),
                             background=c["field"], foreground=c["foreground"],
                             selectbackground=c["selected"], selectforeground=c["foreground"],
                             relief="flat", borderwidth=0, highlightthickness=0)
        for value in values:
            listing.insert("end", "  " + str(value))
        self.listing = listing
        current = self.box.get()
        index = values.index(current) if current in values else 0
        listing.selection_set(index)
        listing.activate(index)
        listing.bind("<ButtonRelease-1>", self.choose)
        listing.bind("<Return>", self.choose)
        listing.bind("<Escape>", self.escape)
        listing.bind("<Tab>", self.escape)
        self.place(len(values))
        if len(values) > int(listing.cget("height")):
            from tkinter import ttk
            scrollbar = ttk.Scrollbar(holder, command=listing.yview)
            listing.configure(yscrollcommand=scrollbar.set)
            scrollbar.pack(side="right", fill="y")
        listing.pack(side="left", fill="both", expand=True)
        listing.see(index)
        listing.focus_set()
        return "break"

    def place(self, count):
        box, window = self.box, self.window
        window.update_idletasks()
        line = self.listing.winfo_reqheight() // max(1, int(self.listing.cget("height")))
        top = box.winfo_rooty() - window.winfo_rooty()
        below = window.winfo_height() - (top + box.winfo_height()) - 8
        above = top - 8
        room = max(below, above)
        rows = max(3, min(self.rows, count, room // max(1, line)))
        self.listing.configure(height=rows)
        height = rows * line + 4
        y = top + box.winfo_height() + 2 if below >= height or below >= above else top - height - 2
        x = box.winfo_rootx() - window.winfo_rootx()
        self.frame.place(x=x, y=max(4, y), width=box.winfo_width())
        self.frame.lift()

    def choose(self, _event=None):
        if self.listing is not None and self.listing.curselection():
            value = self.box.cget("values")[self.listing.curselection()[0]]
            self.box.set(value)
            self.box.event_generate("<<ComboboxSelected>>")
        self.close()
        self.box.focus_set()
        return "break"

    def escape(self, _event=None):
        self.close()
        self.box.focus_set()
        return "break"

    def click_anywhere(self, event):
        if self.frame is None or not isinstance(event.widget, tk.Misc):
            return
        path = str(event.widget)
        if not (path.startswith(str(self.frame)) or path == str(self.box)):
            self.close()

    def close(self):
        if self.frame is not None and self.frame.winfo_exists():
            self.frame.destroy()
        self.frame = None
        self.listing = None
