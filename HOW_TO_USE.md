# SurMuy

## Screenshot chat

Double-click the **SurMuy** Windows shortcut to open the app. Use
the **Capture** menu for screenshots and **New chat** beside the message field
to start fresh. Ctrl+N also starts a new chat when the panel has focus.
Esc or the close button hides the window. Click the SurMuy icon in the
notification area near Wi-Fi to reopen it, or look under the **^** overflow
arrow. Right-click the icon for **Exit**. Ctrl+Shift+Space also toggles the window.

The app runs OCR and screenshot chat together. The existing Windows Startup
shortcut goes through `start_daemon.vbs`, which now opens the same app. During
migration, the app uses the existing OCR process if it is already running.

| Shortcut | Action |
|---|---|
| **Ctrl + Shift + 1** | Drag a region on any monitor and release to send it. Esc cancels. |
| **Ctrl + Shift + 2** | Send the entire desktop, including all monitors. |
| **Ctrl + Shift + 3** | Capture and send the last selected region again. |
| **Ctrl + Shift + 4** | Ask a question out loud; it continues the current chat. Press again to send at once; Esc cancels. |
| **Ctrl + Shift + Space** | Open or hide the chat panel. Esc also hides the panel. |
| **Ctrl + Shift + Q** | Quit SurMuy. **Capture → Quit SurMuy** does the same. |

Press **Ctrl+Shift+Space**, type a message, and press **Enter** to start a text chat.
Use **New chat** to clear the conversation and detach the previous screenshot.

Use **Sessions → Save session** (Ctrl+S) to keep a conversation as a local chat file.
Give the session a name and the app saves it in `chats/`. The file includes
completed exchanges, any draft, and any attached screenshot.
Use **Sessions → Saved sessions** (Ctrl+O) to pick a chat from the in-app list.
After saving or opening a session, completed replies auto-save to that file.
Use **New chat** to start an unsaved session. Opening a file keeps its contents
local until you send a message.
New sessions are saved manually by default. Turn on **Sessions → Auto-save new
sessions** to save each new chat after its first completed reply, with a title
derived locally from your first message.
Choose **Dark**, **Light**, or **Match screen** under **Sessions → Theme**.
Match screen checks whether the monitor is mostly light or dark, then colors the
panel and corner answers to suit. It keeps checking while the panel is open. The
check runs on this PC and the sampled pixels are not saved or sent.
API-key requests use the selected model's **Context budget (tokens)** in AI
settings, with 2,048 tokens reserved for its reply. The app sends recent
turns and a reusable summary of any earlier turns it compacted. The full
transcript stays in saved sessions. Keep the adjacent `.attachments/` directory
when moving a saved session so it can still find its screenshots and documents.
Token counts, estimates, and cache usage appear in `logs/api-usage.jsonl`.

Capture sends a PNG immediately to the selected provider. To ask a specific first
question, type it into the chat input before capturing. Otherwise the app asks the
agent to answer the question shown or describe the image. Press Enter to ask a
follow-up about the current screenshot. Each new capture starts a fresh chat.

**Voice questions** let you ask out loud. Click the **microphone button** next to
Send, or press **Ctrl+Shift+4** anywhere. SurMuy takes a screenshot of the whole
desktop, then listens; the status line (or, with the panel hidden, a note in the
corner) shows a level meter so you can see sound coming in. Ask your question and
pause for about two seconds: SurMuy turns your words into text and sends them with
the screenshot. Click the square (or press Ctrl+Shift+4) to send before the pause,
or press Esc to cancel. Turn off **Capture → Send voice question when I pause** to
send only when you click or press the key.

Unlike a capture, a voice question **continues the current chat**: earlier
questions and answers are kept, and each new screenshot joins the conversation.
Asked from the open panel, the answer appears in the chat. Asked with Ctrl+Shift+4
while the panel is hidden, it appears in the corner. For 4 seconds after a corner
answer appears, Ctrl+Shift+4 is ignored so a late press cannot clear it. Turn off
**Capture → Include screenshot with voice questions** to ask without a new screenshot.

By default it hears both your **microphone** and the **computer's own sound**, so
it can catch a question asked in a video call or a video. Change that under
**Capture → Voice listens to**. Speech is turned into text on this PC with Whisper
(the *small* model); audio is never saved or sent, only the text of your question.
The first voice question downloads the model once (about 480 MB) to
`%USERPROFILE%\.cache\huggingface`. **Capture → Voice language** is set to
**Detect automatically**; choosing your language skips the detection and makes
the text a little faster and more accurate, especially for short questions.
If your voice is not heard, check that the microphone is not muted
(**Settings → System → Sound → Input**, or the laptop's mic-mute key) and that
Windows lets desktop apps use it (**Settings → Privacy & security → Microphone**).

**Show answers in corner** is on by default in the **Capture** menu. After a
capture, the chat stays hidden and the reply appears at the lower-right corner
of the capture monitor. Click the text to dismiss it early, or open the chat to
read the full reply. Turn the option off to keep using the chat window for replies.

Open **Sessions → AI instructions** to apply the same instruction to typed messages
and screenshots while the app is open. **Capture → Capture response** offers
**Answer or describe**, **Answer questions**, and **Describe screenshot**.
A message typed before capture takes priority over the default response mode.
Choose **Attach only** to add the screenshot to the current chat and wait for
your question. Use **📎** beside the message field to attach one image, text
file, PDF, or Word document, or paste an image or copied file with Ctrl+V.
Document attachments send extracted text. PDFs are read up to 25 pages and
long document text is limited to 24,000 characters. Click **×** beside the
attachment to remove it.

API-key requests include a new attachment on its first send. Later replies
can retrieve it when you refer to it, for example with “that screenshot” or
“image 1.” Unrelated requests skip the upload. Codex, Antigravity and Claude Code
send the active attachment once per live conversation. Replacing or removing it
starts a fresh native conversation using the existing chat history.
Check **Answer letters only** in the Capture menu for choices such as
`B` or `A,C` without an explanation. These settings apply to captures, including
repeat captures. A message typed before capture is sent alongside them once.
Turn on **Auto-switch when out of tokens** in the agent picker to retry a
message with another connected provider when the current one reaches its usage
or rate limit. Signed-in accounts are tried before API keys. The chat, including
its screenshot, is sent to the new provider, which stays selected afterward.
Changing providers for a follow-up sends the current screenshot and prior
successful turns to the newly selected provider. Wait for the current request
to finish before capturing again.

The compact panel is an ordinary window when open and can be visible during
desktop sharing. The app hides the panel during its own captures.

- **Gemini** has two tabs under the gear:
  - **Google sign-in** (no app to install): click **Sign in with Google**, sign
    in to Google AI Studio in the browser, click **Create API key**, then **Copy**.
    SurMuy picks the key up from the clipboard, connects, chooses the newest
    numbered Flash model and saves. The key is free.
  - **Antigravity app**: a Google login with no key, through Google's Antigravity
    CLI (`agy`). Install it from https://antigravity.google first. The Gemini CLI
    (`gemini`) no longer accepts Google login, so it can't be used instead.
  The model list shows only Gemini chat models, newest first (speech, image,
  music, agent and research models are hidden). When Google is busy, answers can
  be slow or fail with "high demand"; a lighter model such as a Flash-Lite one
  usually answers fastest then.
- **OpenAI** offers **Account sign-in** through the local Codex CLI (**Sign in
  with ChatGPT**) and **API key**.
- **Claude** offers **Account sign-in** through the local Claude Code CLI
  (**Sign in with Claude**), which uses a claude.ai Pro or Max plan, and
  **API key**.
  Claude Code runs with its tools, MCP servers, hooks and CLAUDE.md turned off,
  so it only answers.
- Account chat keeps Codex or Antigravity running, or resumes Claude Code, and reuses the
  conversation for follow-ups. A fresh capture or **New chat** starts a separate
  conversation. The first request can still take longer while it starts.
  Older Codex installations may fall back to a one-shot command.
- **OpenCode** uses the installed Windows OpenCode CLI. Select **Account sign-in**,
  click **OpenCode sign-in** to connect a provider in its console, and select
  a model. If OpenCode is already connected, use **Load models**.
  **API key** uses an OpenCode Console API key directly. Load models and save
  your selection. This mode can run without the OpenCode CLI.
- **Claude** (API key), **Kimi**, and **DeepSeek** use their API keys. Choose the
  provider, enter its key, click **Load models**, and save your selection. Claude
  keys need API credits on the Claude Console account
  (https://platform.claude.com/settings/billing); for a claude.ai Pro/Max plan,
  use Claude's Account sign-in instead.
- **Custom API** accepts an OpenAI-compatible base URL and an optional key.
  Use HTTPS for remote servers or HTTP for local loopback servers. Load models
  or enter the model ID if the server does not publish a catalog.
- After connecting, use the **model picker beside the provider** to switch
  models. Screenshots require a model with image input support. API keys and
  connection preferences are kept in Windows Credential Manager, or the system
  keyring on Linux.
- Existing `GEMINI_API_KEY` and `SCREEN_CHAT_GEMINI_MODEL` environment settings
  still work as a fallback if you have no Gemini key saved in the app.

Provider adapters are registered in `src/vision_agents.py`. An adapter receives an
optional Pillow image, previous question/answer pairs, and the current question.

A tool that reads text off my screen so an AI agent can answer QCM / quiz questions.

## Linux

SurMuy runs on Linux with X11 or Wayland (tested target: GNOME on Wayland).
The window runs through XWayland on Wayland.

**Install**

```bash
linux/install.sh --shortcuts        # add --ocr to also bind the OCR watch keys
```

The script lists any missing system packages (Tk, PyGObject, libsecret) with the
install command for your distribution. It also creates `.venv/` and adds
**SurMuy** to the app menu. With `--shortcuts` it adds GNOME keyboard shortcuts:
Ctrl+Shift+Space, Ctrl+Shift+1/2/3/4 and Ctrl+Shift+Q. Change or remove them under
Settings › Keyboard › Keyboard Shortcuts › Custom Shortcuts, or run
`.venv/bin/python src/surmuy_ctl.py remove-shortcuts`.

Add `--gesture` to install the **SurMuy Pointer** GNOME extension, then log out
and back in to load it. It lets SurMuy read the pointer for mouse-gesture capture
and take screenshots without the screen flash and shutter sound. Only SurMuy's
own processes can use it.

To start or quit from a terminal:

```bash
.venv/bin/python -B src/surmuy_ctl.py show
.venv/bin/python -B src/surmuy_ctl.py quit
```

**How it differs from Windows**

- Wayland doesn't let apps register global hotkeys. The shortcuts are desktop
  shortcuts that run `src/surmuy_ctl.py <command>`, which passes the command to
  the running app (or starts it). Commands: `show`, `toggle`, `region`,
  `desktop`, `repeat`, `voice`, `quit`, `ocr-watch`, `ocr-manual`, `ocr-reread`,
  `ocr-show`, `ocr-stop`. On other desktops, bind those commands in the desktop's
  own keyboard settings.
- On GNOME Wayland with the SurMuy Pointer extension loaded, screenshots are
  taken inside GNOME Shell: no flash, no sound. Without it, they go through the
  desktop's screenshot portal, with GNOME's shutter sound muted for the capture.
  The screen still flashes then.
- The portal needs screenshot permission for the app ID `surmuy` (the app-menu
  launcher). If captures fail with "Screenshot permission was denied", grant it:
  ```bash
  gdbus call --session --dest org.freedesktop.impl.portal.PermissionStore \
    --object-path /org/freedesktop/impl/portal/PermissionStore \
    --method org.freedesktop.impl.portal.PermissionStore.SetPermission \
    screenshot true screenshot surmuy "['yes']"
  ```
  GNOME can't ask by itself because SurMuy hides its window just before capturing.
- There's no notification-area icon. Open SurMuy from the app menu or with
  Ctrl+Shift+Space. The close button only hides the window; quit with
  **Capture → Quit SurMuy** or Ctrl+Shift+Q.
- API keys are stored in the system keyring (GNOME Keyring or KWallet) through libsecret.
- OCR uses Tesseract when it is installed (`tesseract` plus the `fra`/`eng`
  language data). The status line shows "OCR off" without it.
- Mouse-gesture capture needs the SurMuy Pointer extension on Wayland
  (`--gesture`). Desktop hold-to-paste and "Paste after Copy" in corner replies
  aren't available: Wayland doesn't let apps type into other windows.
- Codex, Antigravity and Claude Code sign-in need `codex` / `agy` / `claude` on
  your `PATH`.

## For me (the user) — watch mode

1. Press **Ctrl + Alt + Q** once, drag a box over the question area, release.
   It now **locks that box and keeps watching it**.
2. When the question changes, it auto-captures the new text and pops a notice.
   Just say **"go"** (or "next") to the agent for each answer — no re-selecting.
3. Press **Ctrl + Alt + S** to stop watching, **Ctrl + Alt + Q** to pick a new box.

Hotkeys:
- **Ctrl + Alt + Q** — select a box + AUTO-watch (reads whenever text changes)
- **Ctrl + Alt + W** — select a box in MANUAL mode (idle; reads only on F8)
- **Ctrl + Alt + V** — flash the box outline on screen to confirm where it is
- **F8** — re-read the locked box right now (force)
- **Ctrl + Alt + S** — stop watching
- **Ctrl + Alt + X** — quit the daemon

Two modes:
- **Auto (Ctrl+Alt+Q):** polls the box and captures on every change. Hands-free
  but uses a little CPU continuously.
- **Manual (Ctrl+Alt+W):** sets the box and then does nothing until you press
  F8. Zero processing between questions — lightest option.

Captured text is saved to `screen_text.txt`; a running history goes to `qcm_log.txt`.

- The daemon **auto-starts on login** (shortcut in the Windows Startup folder),
  so the hotkeys are always ready. No agent needed to start it.

## For the AI agent (paste this if it's a new session)

> This folder contains an OCR screen reader. The user presses **Ctrl+Alt+Q**,
> drags a box over a question, and the recognized text is written to
> `screen_text.txt`. When the user says **"go"**, read `screen_text.txt` and
> answer the question(s) in it. Do NOT re-run capture yourself — the user
> triggers it with the hotkey; you just read the file.

## Files

| File | Purpose |
|------|---------|
| `src/read_screen.py` | Capture and OCR (Windows OCR or Tesseract) |
| `src/reader_daemon.py` | OCR shortcut listener |
| `src/desktop.py` | Platform layer: capture, monitors, fonts |
| `src/surmuy_ctl.py` | Linux command and shortcut tool |
| `linux/install.sh` | Linux setup |
| `linux/gnome-extension/` | SurMuy Pointer GNOME extension: pointer position and silent screenshots |
| `start_daemon.vbs` | Opens the app through the existing Windows Startup entry |
| `logs/daemon.log` | OCR diagnostics created when the app starts its OCR worker |
| `.local/archive/` | Previous launchers and test files, excluded from Git |
| `screen_text.txt` | Where the recognized text lands — the agent reads this |

## If the hotkey stops working

Exit from the notification-area icon and reopen the **SurMuy** shortcut.

## Accuracy / languages

- Default OCR language is **French** (falls back to English if French isn't installed).
- Installed engines are English only right now. To add French (one time, as admin):
  ```powershell
  Add-WindowsCapability -Online -Name "Language.OCR~~~fr-FR~0.0.1.0"
  ```
  Then restart the daemon (Ctrl+Alt+X, then double-click `start_daemon.vbs`).
- Crop tight with the box for the cleanest results.
