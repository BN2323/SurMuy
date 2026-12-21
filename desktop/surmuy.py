"""SurMuy for Linux and macOS."""

from functools import partial
import os
from pathlib import Path
from queue import Empty, Queue
import shutil
import subprocess
import sys
import tempfile
from threading import Thread
import time
import tkinter as tk
from tkinter import filedialog, ttk

from PIL import Image, ImageGrab

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from api_context import ApiContext
from attachments import read_attachment
from chat_files import load_chat, save_chat
from reply_format import plain_reply
from vision_agents import API_KEY, PROVIDER_CHOICES, PROVIDERS, list_models


BACKENDS = {name: modes[API_KEY] for name, modes in PROVIDER_CHOICES.items() if API_KEY in modes}
CAPTURE_PROMPT = ("Solve the visible task. For multiple choice give only the selected options. "
                  "For written tasks preserve required structure. Label answers if there are multiple questions.")


def capture_screen(region):
    time.sleep(0.2)  # Give the compositor time to hide the chat window.
    with tempfile.TemporaryDirectory(prefix="surmuy-capture-") as folder:
        path = Path(folder) / "capture.png"
        if sys.platform == "darwin":
            command = ["/usr/sbin/screencapture", "-x", *(["-i"] if region else []), str(path)]
        elif shutil.which("grim") and (not region or shutil.which("slurp")):
            geometry = []
            if region:
                selection = subprocess.run(["slurp"], capture_output=True, text=True, timeout=120)
                if selection.returncode or not selection.stdout.strip():
                    return None
                geometry = ["-g", selection.stdout.strip()]
            command = ["grim", *geometry, str(path)]
        elif shutil.which("gnome-screenshot"):
            command = ["gnome-screenshot", *(["-a"] if region else []), "-f", str(path)]
        elif shutil.which("spectacle"):
            command = ["spectacle", "-b", "-n", "-r" if region else "-f", "-o", str(path)]
        elif not region and os.environ.get("DISPLAY") and not os.environ.get("WAYLAND_DISPLAY"):
            return ImageGrab.grab()
        else:
            raise RuntimeError("Install a compatible screenshot tool or use Attach file.")
        result = subprocess.run(command, capture_output=True, timeout=120)
        if path.is_file():
            with Image.open(path) as image:
                return image.convert("RGB")
        if result.returncode and result.stderr.strip():
            raise RuntimeError("Screen capture failed. Check screen permissions or use Attach file.")
        return None


class DesktopChat:
    def __init__(self, root):
        self.root = root
        root.title("SurMuy")
        root.geometry("700x540")
        root.minsize(510, 400)
        self.history = []
        self.context = ApiContext()
        self.busy = False
        self.events = Queue()
        self.keys = {}
        self.provider = tk.StringVar(value="OpenAI")
        self.model = tk.StringVar()
        self.key = tk.StringVar()
        self.url = tk.StringVar()
        self.instructions = tk.StringVar()
        self.draft = tk.StringVar()
        self.status = tk.StringVar(value="Choose a provider and load its models.")
        self.attachment = tk.StringVar()

        panel = ttk.Frame(root, padding=14)
        panel.pack(fill="both", expand=True)
        toolbar = ttk.Frame(panel)
        toolbar.pack(fill="x", pady=(0, 8))
        providers = ttk.Combobox(toolbar, textvariable=self.provider, values=tuple(BACKENDS),
                                 state="readonly", width=12)
        providers.pack(side="left")
        providers.bind("<<ComboboxSelected>>", self.select_provider)
        self.models = ttk.Combobox(toolbar, textvariable=self.model, width=22)
        self.models.pack(side="left", padx=6)
        ttk.Button(toolbar, text="AI settings", command=self.settings).pack(side="left")
        self.menu(toolbar, "Chat", (("New chat", self.clear), ("Open chat", self.open_chat),
                                   ("Save chat", self.save_chat))).pack(side="right")

        transcript = ttk.Frame(panel)
        transcript.pack(fill="both", expand=True)
        self.messages = tk.Text(transcript, wrap="word", state="disabled", background="#18212d",
                                foreground="#f0f4fa", padx=12, pady=10, borderwidth=0)
        scroll = ttk.Scrollbar(transcript, command=self.messages.yview)
        scroll.pack(side="right", fill="y")
        self.messages.configure(yscrollcommand=scroll.set)
        self.messages.pack(side="left", fill="both", expand=True)
        self.messages.tag_configure("speaker", foreground="#91c9ff")

        actions = ttk.Frame(panel)
        actions.pack(fill="x", pady=(8, 5))
        self.menu(actions, "Capture", (("Select region", partial(self.capture, True)),
                                       ("Full desktop", partial(self.capture, False)))).pack(side="left")
        ttk.Button(actions, text="Attach file", command=self.attach_file).pack(side="left", padx=5)
        ttk.Label(actions, textvariable=self.attachment).pack(side="left")
        ttk.Button(actions, text="Remove attachment", command=self.detach).pack(side="right")
        composer = ttk.Frame(panel)
        composer.pack(fill="x")
        entry = ttk.Entry(composer, textvariable=self.draft)
        entry.pack(side="left", fill="x", expand=True, padx=(0, 6))
        entry.bind("<Return>", lambda _: self.send())
        ttk.Button(composer, text="Send", command=self.send).pack(side="right")
        ttk.Label(panel, textvariable=self.status, wraplength=460).pack(anchor="w", pady=(7, 0))
        entry.focus_set()
        root.after(50, self.drain)

    @staticmethod
    def menu(parent, text, commands):
        button = ttk.Menubutton(parent, text=text)
        menu = tk.Menu(button, tearoff=False)
        button.configure(menu=menu)
        for title, command in commands:
            menu.add_command(label=title, command=command)
        return button

    def select_provider(self, _event):
        key, url = self.keys.get(self.provider.get(), ("", ""))
        self.key.set(key)
        self.url.set(url)
        self.models.configure(values=())
        self.model.set("")

    def settings(self):
        if self.busy:
            return
        provider = self.provider.get()
        dialog = tk.Toplevel(self.root)
        dialog.title(f"{provider} settings")
        dialog.transient(self.root)
        form = ttk.Frame(dialog, padding=14)
        form.pack(fill="both", expand=True)
        fields = [("API key (kept for this run)", self.key, "*")]
        if provider == "Custom API":
            fields.append(("Base URL", self.url, ""))
        fields.append(("AI instructions", self.instructions, ""))
        for label, value, mask in fields:
            ttk.Label(form, text=label).pack(anchor="w")
            ttk.Entry(form, textvariable=value, show=mask, width=46).pack(fill="x", pady=(0, 7))

        def apply(load):
            key, url = self.key.get().strip(), self.url.get().strip()
            self.keys[provider] = key, url
            dialog.destroy()
            if load:
                def loaded(models):
                    if self.provider.get() == provider:
                        self.models.configure(values=models)
                        self.model.set(models[0] if models else "")
                    self.status.set("Choose a model." if models else "No models returned. Enter a model ID.")

                self.run(partial(list_models, BACKENDS[provider], key, base_url=url), loaded, "Loading models…")

        ttk.Button(form, text="Load models", command=partial(apply, True)).pack(side="left")
        ttk.Button(form, text="Done", command=partial(apply, False)).pack(side="right")
        dialog.grab_set()

    def set_attachment(self, name, image, text):
        self.context.attach(name, image, text)
        self.attachment.set(name)

    def detach(self):
        if not self.busy:
            self.set_attachment("", None, "")

    def capture(self, region):
        if self.busy:
            return
        self.root.withdraw()
        self.root.update_idletasks()

        def ready(image):
            if image is not None:
                self.set_attachment("Screenshot", image, "")
            self.status.set("Screenshot attached. Click Send to ask." if image else "Capture cancelled.")

        self.run(partial(capture_screen, region), ready, "Capturing…", reveal=True)

    def attach_file(self):
        if self.busy:
            return
        path = filedialog.askopenfilename(parent=self.root)
        if path:
            self.run(partial(read_attachment, path),
                     lambda result: (self.set_attachment(Path(path).name, *result), self.status.set("Attachment ready.")),
                     "Reading attachment…")

    def send(self):
        if self.busy:
            return
        provider, model = self.provider.get(), self.model.get().strip()
        key, url = self.keys.get(provider, ("", ""))
        if not model or (not key and provider != "Custom API"):
            self.status.set("Configure an API key and model first.")
            return
        question = self.draft.get().strip() or (CAPTURE_PROMPT if self.context.pending else "")
        if not question:
            return
        instructions = self.instructions.get()

        def answered(answer):
            if not answer:
                self.status.set("The provider returned no text.")
                return
            self.history.append((question, answer))
            self.append("You", question)
            self.append("Assistant", answer)
            if self.draft.get().strip() == question:
                self.draft.set("")
            self.attachment.set("")
            self.status.set("Reply received.")

        ask = PROVIDERS[BACKENDS[provider]]
        self.run(partial(ask, None, tuple(self.history), question, key=key, model=model, base_url=url,
                         api_state=self.context, instructions=instructions), answered, "Waiting for reply…")

    def append(self, speaker, text):
        self.messages.configure(state="normal")
        self.messages.insert("end", speaker + "\n", "speaker")
        self.messages.insert("end", plain_reply(text) + "\n\n")
        self.messages.configure(state="disabled")
        self.messages.see("end")

    def clear(self):
        if self.busy:
            return
        self.history.clear()
        self.context = ApiContext()
        self.attachment.set("")
        self.draft.set("")
        self.messages.configure(state="normal")
        self.messages.delete("1.0", "end")
        self.messages.configure(state="disabled")
        self.status.set("New chat.")

    def save_chat(self):
        if self.busy:
            return
        path = filedialog.asksaveasfilename(parent=self.root, defaultextension=".chat.json")
        if path:
            try:
                save_chat(path, self.history, None, self.draft.get(), context=self.context,
                          instructions=self.instructions.get())
                self.status.set("Chat saved.")
            except (OSError, ValueError) as exc:
                self.status.set(str(exc))

    def open_chat(self):
        if self.busy:
            return
        path = filedialog.askopenfilename(parent=self.root, filetypes=[("SurMuy chat", "*.json")])
        if not path:
            return
        try:
            history, draft, context, missing, instructions = load_chat(path)
        except (OSError, ValueError) as exc:
            self.status.set(str(exc))
            return
        self.clear()
        self.history, self.context = history, context
        self.draft.set(draft)
        self.instructions.set(instructions or "")
        pending = context.attachments.get(context.pending)
        if pending:
            self.attachment.set(pending.name)
        for question, answer in history:
            self.append("You", question)
            self.append("Assistant", answer)
        self.status.set("Chat opened with missing attachments." if missing else "Chat opened.")

    def run(self, action, success, status, *, reveal=False):
        self.busy = True
        self.status.set(status)

        def work():
            try:
                self.events.put((success, action(), reveal))
            except Exception as exc:
                self.events.put((None, str(exc), reveal))

        Thread(target=work, daemon=True).start()

    def drain(self):
        try:
            while True:
                callback, value, reveal = self.events.get_nowait()
                self.busy = False
                if reveal:
                    self.root.deiconify()
                if callback is None:
                    self.status.set(value)
                else:
                    callback(value)
        except Empty:
            self.root.after(50, self.drain)


if __name__ == "__main__":
    root = tk.Tk()
    DesktopChat(root)
    root.mainloop()
