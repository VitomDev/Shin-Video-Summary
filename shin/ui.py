"""Tkinter interface."""
import logging
import os
import re
import subprocess
import sys
import threading
import time
import tkinter as tk
import webbrowser
from tkinter import filedialog, ttk

from . import APP_NAME, AUTHOR, GITHUB_REPO, __version__, core, storage
from .i18n import t, set_language

log = logging.getLogger("shin")
IS_WIN = sys.platform == "win32"
BASE_DIR = getattr(sys, "_MEIPASS", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

def system_uses_light_theme():
    """Whether apps should be light, as set in Windows (Personalization > Colors).
    SHIN_THEME=light|dark overrides it."""
    forced = os.environ.get("SHIN_THEME", "").lower()
    if forced in ("light", "dark"):
        return forced == "light"
    try:
        if IS_WIN:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                                r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as key:
                return winreg.QueryValueEx(key, "AppsUseLightTheme")[0] == 1
    except (OSError, ImportError):
        pass
    return False


LIGHT = system_uses_light_theme()
if LIGHT:
    BG, FG, MUTED, ACCENT, FIELD = "#f7f7f9", "#1c1c21", "#6a6a74", "#c9623f", "#ffffff"
    RAISED, RAISED_HOVER, LINE, ACCENT_HOVER = "#e9e9ee", "#dcdce3", "#e2e2e8", "#b0532f"
    DISABLED_FG, FIELD_DISABLED, PLACEHOLDER = "#a5a5ad", "#efeff3", "#9a9aa3"
    ERROR, SUCCESS, SCROLL, SCROLL_ACTIVE = "#c0392b", "#2e8b46", "#c9c9d1", "#b0b0b9"
else:
    BG, FG, MUTED, ACCENT, FIELD = "#16161a", "#e8e8ea", "#8a8a93", "#d97757", "#222228"
    RAISED, RAISED_HOVER, LINE, ACCENT_HOVER = "#2c2c34", "#383841", "#2a2a31", "#c4664a"
    DISABLED_FG, FIELD_DISABLED, PLACEHOLDER = "#5c5c64", "#1c1c21", "#6b6b74"
    ERROR, SUCCESS, SCROLL, SCROLL_ACTIVE = "#e07a6a", "#7bc47f", "#33333b", "#44444d"
APP_ID = "VitomDev.ShinVideoSummary"  # Windows groups the taskbar button (and its icon) by this id
FAMILY = "Segoe UI" if IS_WIN else "DejaVu Sans"
FONT, SMALL = (FAMILY, 11), (FAMILY, 9)
BOLD = (FAMILY + " Semibold", 10) if IS_WIN else (FAMILY, 10, "bold")
HEAD = (FAMILY + " Semibold", 12) if IS_WIN else (FAMILY, 12, "bold")
TITLE = (FAMILY + " Semibold", 16) if IS_WIN else (FAMILY, 16, "bold")
BRAND = (FAMILY + " Semibold", 13) if IS_WIN else (FAMILY, 13, "bold")
BIG = (FAMILY, 12)

CREDITS = [
    ("yt-dlp", "Unlicense", "https://github.com/yt-dlp/yt-dlp"),
    ("faster-whisper", "MIT", "https://github.com/SYSTRAN/faster-whisper"),
    ("CTranslate2", "MIT", "https://github.com/OpenNMT/CTranslate2"),
    ("PyAV / FFmpeg", "BSD / LGPL", "https://github.com/PyAV-Org/PyAV"),
    ("ONNX Runtime", "MIT", "https://github.com/microsoft/onnxruntime"),
    ("Python / Tkinter", "PSF", "https://www.python.org"),
]
SHORTCUTS = [("Enter", "sc_run"), ("Esc", "sc_cancel"), ("Ctrl+L", "sc_link"),
             ("Ctrl+S", "sc_export"), ("Ctrl+P", "sc_ask"), ("Ctrl+H", "sc_history"),
             ("Ctrl+,", "sc_settings"), ("F1", "sc_about")]


def asset(name):
    return os.path.join(BASE_DIR, "assets", name)


def fmt(n):
    return f"{n:,}".replace(",", ".")


def open_path(path):
    if IS_WIN:
        os.startfile(path)
    else:
        subprocess.Popen(["xdg-open", path])


def short_path(path):
    return path[:22] + "…" + path[-36:] if path and len(path) > 60 else path


def error_text(exc):
    if isinstance(exc, core.UserError):
        return t(exc.key, **exc.kw)
    log.exception("Unexpected error")
    return t("err_unexpected", detail=storage.redact(exc)[:300])


def hover(widget, normal, over, option="bg"):
    """Change one option of a widget while the mouse is over it (skipped while it is disabled)."""
    def set_to(value):
        if str(widget.cget("state")) != "disabled":
            widget.config(**{option: value})
    widget.bind("<Enter>", lambda e: set_to(over), add="+")
    widget.bind("<Leave>", lambda e: set_to(normal), add="+")


def flat_button(parent, text, command, primary=False):
    bg = parent["bg"]
    b = tk.Button(parent, text=text, command=command, relief="flat", cursor="hand2", bd=0,
                  bg=ACCENT if primary else bg, fg="white" if primary else MUTED,
                  activebackground=ACCENT_HOVER if primary else bg,
                  activeforeground="white" if primary else FG, highlightthickness=0,
                  font=BOLD if primary else SMALL, padx=12 if primary else 6)
    if primary:
        hover(b, ACCENT, ACCENT_HOVER)
    else:
        hover(b, MUTED, FG, "fg")
    return b


def smooth_scroll(text, step=100):
    """Mouse-wheel scrolling of a Text widget that glides a few pixels per frame instead of jumping lines."""
    step = int(step * text.winfo_fpixels("1i") / 96)  # the same distance on high-DPI screens
    state = {"left": 0.0, "job": None}

    def tick():
        left = state["left"]
        move = int(left * 0.22) or (1 if left > 0 else -1)  # ease out: big steps first, then slower
        first, last = text.yview()
        if (move < 0 and first <= 0) or (move > 0 and last >= 1) or abs(left) < 1:
            state["left"], state["job"] = 0.0, None  # reached an end or done
            return
        text.yview_scroll(move, "pixels")
        state["left"] = left - move
        state["job"] = text.after(10, tick)

    def wheel(e):
        if e.num in (4, 5):  # X11
            notches = -1 if e.num == 4 else 1
        else:
            notches = -e.delta / 120
        if (notches > 0) != (state["left"] > 0):
            state["left"] = 0.0  # changed direction: drop what was left
        state["left"] += notches * step
        if state["job"] is None:
            tick()
        return "break"

    for seq in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
        text.bind(seq, wheel)


def pill_button(parent, text, command):
    """A quiet button with a background, for actions on the summary."""
    b = tk.Button(parent, text=text, command=command, relief="flat", cursor="hand2", bd=0,
                  bg=RAISED, fg=FG, activebackground=RAISED_HOVER, activeforeground=FG,
                  disabledforeground=DISABLED_FG, highlightthickness=0, font=(FAMILY, 10), padx=14, pady=3)
    hover(b, RAISED, RAISED_HOVER)
    return b


def nav_link(parent, text, command):
    """Text-only navigation (History, Settings, About)."""
    lbl = tk.Label(parent, text=text, bg=parent["bg"], fg=MUTED, font=(FAMILY, 10), cursor="hand2")
    lbl.bind("<Button-1>", lambda e: command())
    hover(lbl, MUTED, FG, "fg")
    return lbl


_win_icons = {}


def _sharp_icons(win):
    """Tk gives Windows the icon's 24 px frame as the small icon (at 150 % scaling), and the Windows 11
    taskbar draws that one at 36 px: blurry. Hand Windows bigger frames so it only ever scales down."""
    import ctypes
    user32 = ctypes.windll.user32
    user32.LoadImageW.restype = ctypes.c_void_p
    user32.SendMessageW.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_void_p, ctypes.c_void_p]
    user32.SetClassLongPtrW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p]
    hwnd = int(win.wm_frame(), 16)
    for kind, size in ((1, 256), (0, 2 * user32.GetSystemMetrics(11))):  # ICON_BIG; ICON_SMALL at 2x SM_CXICON
        if size not in _win_icons:  # loaded once and kept: every window shares them
            _win_icons[size] = user32.LoadImageW(None, asset("icon.ico"), 1, size, size, 0x10)
        if _win_icons[size]:
            user32.SendMessageW(hwnd, 0x80, kind, _win_icons[size])  # WM_SETICON
            user32.SetClassLongPtrW(hwnd, -14 if kind else -34, _win_icons[size])  # GCLP_HICON / GCLP_HICONSM


def set_icon(win):
    try:
        if IS_WIN:
            win.iconbitmap(default=asset("icon.ico"))  # also the default of every later window
            try:
                win.update_idletasks()
                _sharp_icons(win)
            except (OSError, ValueError, tk.TclError):
                log.exception("Could not set the high-resolution icons")
        else:
            win._icon = tk.PhotoImage(file=asset("icon.png"))
            win.iconphoto(True, win._icon)
    except tk.TclError:
        pass


def combo(parent, choices, current, style="TCombobox"):
    """Readonly combobox over (value, label) pairs; returns (widget, getter)."""
    labels = [label for _, label in choices]
    var = tk.StringVar(value=next((label for v, label in choices if v == current), labels[0]))
    box = ttk.Combobox(parent, textvariable=var, values=labels, state="readonly", style=style,
                       width=max(len(label) for label in labels) + 2)
    return box, lambda: next(v for v, label in choices if label == var.get())


class Dialog(tk.Toplevel):
    def __init__(self, master, title):
        super().__init__(master, bg=BG, padx=20, pady=18)
        self.title(title)
        self.resizable(False, False)
        self.transient(master)
        set_icon(self)
        self.bind("<Escape>", lambda e: self.destroy())

    def show(self):
        self.update_idletasks()
        m = self.master
        x = m.winfo_rootx() + max(0, (m.winfo_width() - self.winfo_width()) // 2)
        y = m.winfo_rooty() + max(0, (m.winfo_height() - self.winfo_height()) // 3)
        self.geometry(f"+{x}+{y}")
        self.grab_set()
        self.focus_set()

    def label(self, parent, text, **kw):
        kw.setdefault("fg", FG)
        kw.setdefault("font", FONT)
        return tk.Label(parent, text=text, bg=BG, anchor="w", justify="left", **kw)

    def link(self, parent, text, action):
        lbl = tk.Label(parent, text=text, bg=BG, fg=ACCENT, font=SMALL, cursor="hand2", anchor="w")
        lbl.bind("<Button-1>", lambda e: action())
        return lbl


class WelcomeDialog(Dialog):
    def __init__(self, app):
        super().__init__(app, t("welcome_title"))
        self.app = app
        png = asset("icon.png")
        if os.path.isfile(png):
            self.logo = tk.PhotoImage(file=png).subsample(8)
            tk.Label(self, image=self.logo, bg=BG).pack()
        self.label(self, t("welcome_title"), font=(FAMILY, 15)).pack(pady=(6, 10))
        for key in ("welcome_what", "welcome_needs", "welcome_whisper", "welcome_privacy", "notice_youtube"):
            self.label(self, t(key), font=(FAMILY, 10), wraplength=520).pack(anchor="w", pady=4)
        row = tk.Frame(self, bg=BG)
        row.pack(fill="x", pady=(14, 0))
        flat_button(row, t("welcome_start"), self.start, primary=True).pack(side="right", ipady=2)
        self.protocol("WM_DELETE_WINDOW", self.start)
        self.show()

    def start(self):
        self.app.cfg["welcomed"] = True
        try:
            storage.save_config(self.app.cfg)
        except OSError:
            self.app.set_status(t("settings_not_saved"))
        self.destroy()
        SettingsDialog(self.app)


class ChoiceDialog(Dialog):
    """A question with buttons: choices are (label, action), the first one is the main one."""

    def __init__(self, app, title, text, choices):
        super().__init__(app, title)
        self.label(self, title, font=HEAD).pack(anchor="w")
        self.label(self, text, font=(FAMILY, 10), wraplength=440).pack(anchor="w", pady=(8, 0))
        row = tk.Frame(self, bg=BG)
        row.pack(fill="x", pady=(16, 0))
        for i, (label, action) in enumerate(choices):
            flat_button(row, label, lambda a=action: (self.destroy(), a()), primary=i == 0).pack(
                side="right", padx=(6, 0), ipady=2)
        flat_button(row, t("cancel"), self.destroy).pack(side="right")
        self.show()


class LoginDialog(Dialog):
    """Asks to sign in to Claude (`claude auth login`) or ChatGPT (`codex login`), waits in the background
    and calls on_done() once signed in."""

    def __init__(self, app, exe, on_done=None, parent=None, kind="claude"):
        title = t("login_title" if kind == "claude" else "codex_login_title")
        super().__init__(parent or app, title)
        self.app, self.exe, self.kind, self.on_done = app, exe, kind, on_done
        self.login, self.token = None, core.CancelToken()
        self.label(self, title, font=HEAD).pack(anchor="w")
        self.label(self, t("login_intro" if kind == "claude" else "codex_login_intro"), font=(FAMILY, 10),
                   wraplength=440).pack(anchor="w", pady=(8, 0))
        self.msg = self.label(self, "", fg=MUTED, font=SMALL, wraplength=440)
        self.msg.pack(anchor="w", pady=(10, 0))
        self.fallback = tk.Frame(self, bg=BG)  # shown only if Claude Code reports a sign-in page
        self.link(self.fallback, t("login_open"), lambda: webbrowser.open(self.login.url)).pack(anchor="w")
        code_row = tk.Frame(self.fallback, bg=BG)
        if kind == "claude":  # Claude Code may show a code to paste back; Codex finishes in the browser
            self.label(self.fallback, t("login_code"), font=SMALL).pack(anchor="w", pady=(8, 2))
            code_row.pack(fill="x")
        self.code = tk.Entry(code_row, bg=FIELD, fg=FG, insertbackground=FG, relief="flat", font=(FAMILY, 10))
        self.code.pack(side="left", fill="x", expand=True, ipady=4)
        self.code.bind("<Return>", lambda e: self.send_code())
        flat_button(code_row, t("login_send"), self.send_code).pack(side="left", padx=(6, 0))
        row = tk.Frame(self, bg=BG)
        row.pack(fill="x", side="bottom", pady=(16, 0))
        self.btn = flat_button(row, t("login_button"), self.start, primary=True)
        self.btn.pack(side="right", ipady=2)
        flat_button(row, t("cancel"), self.close).pack(side="right", padx=(0, 6))
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.bind("<Escape>", lambda e: self.close())
        self.bind("<Return>", lambda e: self.login is None and self.start())
        self.show()
        self.btn.focus_set()

    def start(self):
        self.btn.config(state="disabled")
        self.msg.config(text=t("login_waiting"), fg=MUTED)
        self.token = core.CancelToken()
        self.login = core.CliLogin(self.exe) if self.kind == "claude" else core.CodexLogin(self.exe)
        try:
            self.login.start()
        except OSError as e:
            self.finish(False, str(e))
            return
        threading.Thread(target=self.work, args=(self.login, self.token), daemon=True).start()
        self.watch_url()

    def watch_url(self):
        if not self.winfo_exists() or self.login is None:
            return
        if self.login.url:
            if not self.fallback.winfo_ismapped():
                self.fallback.pack(fill="x", pady=(10, 0))
        else:
            self.after(500, self.watch_url)

    def send_code(self):
        if self.login and self.code.get().strip():
            self.login.send_code(self.code.get())
            self.code.delete(0, "end")

    def work(self, login, token):
        try:
            ok = login.wait(token)
        except core.Cancelled:
            return
        self.after(0, self.finish, ok)

    def finish(self, ok, detail=""):
        if not self.winfo_exists():
            return
        if ok:
            self.app.set_status(t("login_ok"))
            self.destroy()
            if self.on_done:
                self.on_done()
            return
        self.login = None
        self.fallback.pack_forget()
        self.btn.config(state="normal")
        self.msg.config(text=t("login_failed") + (f"\n{detail}" if detail else ""), fg=ERROR)

    def close(self):
        self.token.cancel()
        if self.login:
            self.login.cancel()
        self.destroy()


def backend_label(backend):
    if backend in ("cli", "api", "codex", "custom"):
        return t("backend_" + backend)
    name = core.provider_name(backend)
    return t("backend_local", name=name) if backend in core.LOCAL_PROVIDERS else t("backend_key", name=name)


CODEX_DOWNLOAD = "https://developers.openai.com/codex"


class SettingsDialog(Dialog):
    def __init__(self, app):
        super().__init__(app, t("settings"))
        self.app, cfg = app, app.cfg
        self.check_id = 0
        self.current = cfg["backend"] if cfg["backend"] in core.BACKENDS else "cli"
        self.keys, self.models = dict(cfg.get("keys") or {}), dict(cfg.get("models") or {})
        self.path = tk.StringVar(value=cfg["claude_path"])
        self.codex_path = tk.StringVar(value=cfg.get("codex_path", ""))
        self.key = tk.StringVar(value=cfg["api_key"])
        self.other_key = tk.StringVar()
        self.url = tk.StringVar(value=cfg.get("base_url", ""))
        self.free_model = tk.StringVar()
        self.whisper = tk.BooleanVar(value=cfg["use_whisper"])
        self.updates = tk.BooleanVar(value=cfg["check_updates"])
        g = tk.Frame(self, bg=BG)
        g.pack(fill="both")
        r = 0

        self.label(g, t("connection"), font=HEAD).grid(row=r, column=0, columnspan=3, sticky="w"); r += 1
        pick = tk.Frame(g, bg=BG)
        pick.grid(row=r, column=0, columnspan=3, sticky="w", padx=(24, 0), pady=(8, 0)); r += 1
        self.label(pick, t("provider"), font=(FAMILY, 10)).pack(side="left")
        self.backend_box, self.backend = combo(pick, [(b, backend_label(b)) for b in core.BACKENDS], self.current)
        self.backend_box.pack(side="left", padx=(12, 0))
        self.backend_box.bind("<<ComboboxSelected>>", lambda e: self.switch())

        self.panel_row = r; r += 1
        self.panels = {"cli": self.claude_panel(g), "api": self.claude_key_panel(g), "codex": self.codex_panel(g),
                       "other": self.other_panel(g)}

        model_row = tk.Frame(g, bg=BG)
        model_row.grid(row=r, column=0, columnspan=3, sticky="w", padx=(24, 0), pady=(10, 0)); r += 1
        self.label(model_row, t("model"), font=(FAMILY, 10)).pack(side="left")
        self.claude_model_box, self.claude_model = combo(model_row, [(k, t("model_" + k)) for k in core.MODELS],
                                                         cfg["model"])
        self.free_model_box = ttk.Combobox(model_row, textvariable=self.free_model, width=34)
        self.load_models_btn = flat_button(model_row, t("load_models"), self.load_models)
        self.model_note = self.label(g, "", fg=MUTED, font=SMALL, wraplength=470)
        self.model_note.grid(row=r, column=0, columnspan=3, sticky="w", padx=(24, 0)); r += 1

        test_row = tk.Frame(g, bg=BG)
        test_row.grid(row=r, column=0, columnspan=3, sticky="w", padx=(18, 0), pady=(8, 0)); r += 1
        flat_button(test_row, t("test_connection"), self.test).pack(side="left")
        self.test_result = self.label(test_row, "", fg=MUTED, font=SMALL, wraplength=380)
        self.test_result.pack(side="left", padx=(6, 0))

        self.label(g, t("summary"), font=HEAD).grid(row=r, column=0, columnspan=3, sticky="w", pady=(16, 6)); r += 1
        grid = tk.Frame(g, bg=BG)
        grid.grid(row=r, column=0, columnspan=3, sticky="w", padx=(24, 0)); r += 1
        self.length_box, self.length = combo(grid, [(k, t("length_" + k)) for k in core.LENGTHS], cfg["length"])
        langs = [("app", t("lang_app")), ("video", t("lang_video"))] + [(k, t("lang_" + k)) for k in core.LANGUAGE_NAMES]
        self.slang_box, self.slang = combo(grid, langs, cfg["summary_lang"])
        for i, (text, box) in enumerate(((t("length"), self.length_box), (t("summary_lang"), self.slang_box))):
            self.label(grid, text, font=(FAMILY, 10)).grid(row=i, column=0, sticky="w", pady=3)
            box.grid(row=i, column=1, sticky="w", padx=(12, 0), pady=3)

        self.label(g, t("app"), font=HEAD).grid(row=r, column=0, columnspan=3, sticky="w", pady=(16, 6)); r += 1
        app_grid = tk.Frame(g, bg=BG)
        app_grid.grid(row=r, column=0, columnspan=3, sticky="w", padx=(24, 0)); r += 1
        self.ui_box, self.ui_lang = combo(app_grid, [("es", "Español"), ("en", "English")], cfg["ui_lang"])
        self.label(app_grid, t("ui_lang"), font=(FAMILY, 10)).grid(row=0, column=0, sticky="w")
        self.ui_box.grid(row=0, column=1, sticky="w", padx=(12, 0))
        self.label(app_grid, t("restart_note"), fg=MUTED, font=SMALL).grid(row=0, column=2, sticky="w", padx=(8, 0))
        check = dict(bg=BG, fg=FG, selectcolor=FIELD, activebackground=BG, activeforeground=FG,
                     font=(FAMILY, 10), anchor="w", highlightthickness=0)
        tk.Checkbutton(app_grid, text=t("use_whisper"), variable=self.whisper, **check).grid(
            row=1, column=0, columnspan=3, sticky="w", pady=(6, 0))
        tk.Checkbutton(app_grid, text=t("check_updates"), variable=self.updates, **check).grid(
            row=2, column=0, columnspan=3, sticky="w")
        self.link(app_grid, t("open_data"), lambda: open_path(storage.data_dir())).grid(
            row=3, column=0, columnspan=3, sticky="w", pady=(6, 0))

        row = tk.Frame(self, bg=BG)
        row.pack(fill="x", pady=(18, 0))
        flat_button(row, t("save"), self.save, primary=True).pack(side="right", ipady=2)
        flat_button(row, t("cancel"), self.destroy).pack(side="right", padx=(0, 6))
        self.load_backend(self.current)
        self.show()

    # ----- one panel per kind of connection -----

    def panel(self, parent):
        f = tk.Frame(parent, bg=BG)
        f.columnconfigure(0, weight=1)
        return f

    def claude_panel(self, parent):
        f = self.panel(parent)
        self.path_entry = self.entry(f, self.path, 0)
        flat_button(f, t("browse"), lambda: self.pick_exe(self.path, "claude")).grid(row=0, column=2, padx=(6, 0))
        self.detected = self.label(f, "", fg=MUTED, font=SMALL)
        self.detected.grid(row=1, column=0, columnspan=3, sticky="w", padx=(24, 0))
        account_row = tk.Frame(f, bg=BG)
        account_row.grid(row=2, column=0, columnspan=3, sticky="w", padx=(24, 0))
        self.account = self.label(account_row, "", fg=MUTED, font=SMALL)
        self.account.pack(side="left")
        self.login_btn = flat_button(account_row, t("login_button"), lambda: self.sign_in("claude"))
        return f

    def claude_key_panel(self, parent):
        f = self.panel(parent)
        self.entry(f, self.key, 0, show="•")
        flat_button(f, t("get_key"), lambda: webbrowser.open("https://console.anthropic.com/settings/keys")).grid(
            row=0, column=2, padx=(6, 0))
        self.label(f, t("key_safe") if storage.secrets_are_encrypted() else t("key_plain"), fg=MUTED,
                   font=SMALL).grid(row=1, column=0, columnspan=3, sticky="w", padx=(24, 0))
        return f

    def codex_panel(self, parent):
        f = self.panel(parent)
        self.label(f, t("codex_intro"), fg=MUTED, font=SMALL, wraplength=470).grid(
            row=0, column=0, columnspan=3, sticky="w", padx=(24, 0), pady=(0, 2))
        self.entry(f, self.codex_path, 1)
        flat_button(f, t("browse"), lambda: self.pick_exe(self.codex_path, "codex")).grid(row=1, column=2, padx=(6, 0))
        self.codex_detected = self.label(f, "", fg=MUTED, font=SMALL)
        self.codex_detected.grid(row=2, column=0, columnspan=3, sticky="w", padx=(24, 0))
        account_row = tk.Frame(f, bg=BG)
        account_row.grid(row=3, column=0, columnspan=3, sticky="w", padx=(24, 0))
        self.codex_account = self.label(account_row, "", fg=MUTED, font=SMALL)
        self.codex_account.pack(side="left")
        self.codex_login_btn = flat_button(account_row, t("login_button"), lambda: self.sign_in("codex"))
        self.codex_get = flat_button(account_row, t("get_codex"), lambda: webbrowser.open(CODEX_DOWNLOAD))
        return f

    def other_panel(self, parent):
        f = self.panel(parent)
        self.url_label = self.label(f, t("server_url"), font=SMALL)
        self.url_label.grid(row=0, column=0, columnspan=3, sticky="w", padx=(24, 0), pady=(2, 0))
        self.url_entry = self.entry(f, self.url, 1)
        self.key_label = self.label(f, t("api_key"), font=SMALL)
        self.key_label.grid(row=2, column=0, columnspan=3, sticky="w", padx=(24, 0), pady=(6, 0))
        self.other_key_entry = self.entry(f, self.other_key, 3, show="•")
        self.other_get = flat_button(f, t("get_key"), lambda: webbrowser.open(core.PROVIDERS[self.current][3]))
        self.other_get.grid(row=3, column=2, padx=(6, 0))
        self.other_note = self.label(f, "", fg=MUTED, font=SMALL, wraplength=470)
        self.other_note.grid(row=4, column=0, columnspan=3, sticky="w", padx=(24, 0))
        return f

    def entry(self, parent, var, row, **kw):
        e = tk.Entry(parent, textvariable=var, bg=FIELD, fg=FG, insertbackground=FG, relief="flat",
                     font=(FAMILY, 10), width=46, disabledbackground=FIELD_DISABLED, **kw)
        e.grid(row=row, column=0, columnspan=2, sticky="we", padx=(24, 0), pady=(4, 0), ipady=4)
        return e

    def pick_exe(self, var, name):
        types = [(name, f"{name}.exe {name}.cmd")] if IS_WIN else [(name, name)]
        f = filedialog.askopenfilename(parent=self, title=t("pick_exe", name=name), filetypes=types)
        if f:
            var.set(f)
            self.refresh()

    # ----- switching between connections -----

    def store_current(self):
        """Keep what was typed for the connection on screen before showing another one."""
        b = self.current
        if b in core.PROVIDERS:
            self.keys[b] = storage.clean_key(self.other_key.get())
        if b not in core.CLAUDE_BACKENDS:
            self.models[b] = self.free_model.get().strip()

    def switch(self):
        self.store_current()
        self.load_backend(self.backend())

    def load_backend(self, b):
        self.current = b
        self.backend_box.set(backend_label(b))
        kind = b if b in ("cli", "api", "codex") else "other"
        for name, p in self.panels.items():
            if name == kind:
                p.grid(row=self.panel_row, column=0, columnspan=3, sticky="we", pady=(6, 0))
            else:
                p.grid_remove()
        claude = b in core.CLAUDE_BACKENDS
        if claude:
            self.free_model_box.pack_forget()
            self.load_models_btn.pack_forget()
            self.claude_model_box.pack(side="left", padx=(12, 0))
            self.model_note.config(text="")
        else:
            self.claude_model_box.pack_forget()
            self.free_model.set(self.models.get(b, ""))
            self.free_model_box.config(values=[])
            self.free_model_box.pack(side="left", padx=(12, 0))
            if b != "codex":
                self.load_models_btn.pack(side="left", padx=(6, 0))
            else:
                self.load_models_btn.pack_forget()
            self.model_note.config(text=t("model_note_codex" if b == "codex" else "model_note"))
        if kind == "other":
            custom, local = b == "custom", b in core.LOCAL_PROVIDERS
            for w in (self.url_label, self.url_entry):
                w.grid() if custom else w.grid_remove()
            self.other_key.set(self.keys.get(b, ""))
            for w in (self.key_label, self.other_key_entry):
                w.grid_remove() if local else w.grid()
            self.other_get.config(text=t("get_app" if local else "get_key"))
            if custom:
                self.other_get.grid_remove()
            else:  # local apps have no key: the download button goes next to the note
                self.other_get.grid(row=4 if local else 3, column=2, padx=(6, 0))
            note = (t("local_note", name=core.provider_name(b)) if local else t("custom_note") if custom
                    else t("key_safe") if storage.secrets_are_encrypted() else t("key_plain"))
            self.other_note.config(text=note)
            self.other_note.grid(columnspan=2 if local else 3)
        self.test_result.config(text="")
        self.refresh()

    def refresh(self):
        """Look for Claude Code or Codex and its account, in the background: it can take seconds."""
        kind = self.current
        self.check_id += 1  # an older check still running no longer counts
        if kind not in ("cli", "codex"):
            return
        check, custom = self.check_id, (self.path if kind == "cli" else self.codex_path).get().strip()
        if kind == "cli":
            self.detected.config(text="")
            self.login_btn.pack_forget()
            self.account.config(text=t("checking_account"), fg=MUTED)
        else:
            self.codex_detected.config(text="")
            self.codex_login_btn.pack_forget()
            self.codex_get.pack_forget()
            self.codex_account.config(text=t("checking_account"), fg=MUTED)

        def work():
            exe = state = None
            try:
                exe = core.find_claude(custom) if kind == "cli" else core.find_codex(custom)
                if exe:
                    state = core.cli_auth(exe) if kind == "cli" else core.codex_logged_in(exe)
            except Exception:
                log.exception("Could not check the account")
            self.after(0, lambda: self.winfo_exists() and check == self.check_id and self.show_check(kind, exe, state))

        threading.Thread(target=work, daemon=True).start()

    def show_check(self, kind, found, state):
        if kind == "cli":
            self.detected.config(text=t("detected", path=short_path(found)) if found else t("not_found"))
            self.show_account(state)
        else:
            self.codex_detected.config(text=t("detected", path=short_path(found)) if found else t("codex_not_found"))
            self.show_codex_account(found, state)

    def show_account(self, state):
        if state is None:
            self.account.config(text="")
            self.login_btn.pack_forget()
        elif state["loggedIn"]:
            who = state.get("email") or state.get("authMethod") or ""
            self.account.config(text=t("account_in", who=who), fg=SUCCESS)
            self.login_btn.pack_forget()
        else:
            self.account.config(text=t("account_out"), fg=ERROR)
            self.login_btn.pack(side="left", padx=(8, 0))

    def show_codex_account(self, codex, state):
        self.codex_login_btn.pack_forget()
        self.codex_get.pack_forget()
        if not codex:
            self.codex_account.config(text="")
            self.codex_get.pack(side="left")
            return
        if state:
            self.codex_account.config(text=t("codex_signed_in"), fg=SUCCESS)
        elif state is False:
            self.codex_account.config(text=t("account_out"), fg=ERROR)
            self.codex_login_btn.pack(side="left", padx=(8, 0))
        else:
            self.codex_account.config(text="")

    def sign_in(self, kind):
        exe = core.find_claude(self.path.get().strip()) if kind == "claude" else \
            core.find_codex(self.codex_path.get().strip())
        if exe:
            LoginDialog(self.app, exe, on_done=self.after_login, parent=self, kind=kind)

    def after_login(self):
        if self.winfo_exists():
            self.refresh()
            self.grab_set()

    def load_models(self):
        cfg = dict(self.app.cfg, **self.values())
        self.test_result.config(text=t("loading_models"), fg=MUTED)

        def work():
            try:
                ids = core.list_models(cfg)
                msg, color = t("models_found", n=len(ids)), SUCCESS
            except Exception as e:
                ids, msg, color = [], error_text(e), ERROR
            self.after(0, lambda: self.winfo_exists() and self.show_models(cfg["backend"], ids, msg, color))

        threading.Thread(target=work, daemon=True).start()

    def show_models(self, backend, ids, msg, color):
        self.test_result.config(text=msg, fg=color)
        if backend != self.current or not ids:
            return
        self.free_model_box.config(values=ids)
        if not self.free_model.get().strip():
            self.free_model.set(core.pick_model(ids))

    def values(self):
        self.store_current()
        return dict(backend=self.current, model=self.claude_model(), claude_path=self.path.get().strip(),
                    api_key=storage.clean_key(self.key.get()), keys={k: v for k, v in self.keys.items() if v},
                    models={k: v for k, v in self.models.items() if v}, base_url=self.url.get().strip(),
                    codex_path=self.codex_path.get().strip(), length=self.length(), summary_lang=self.slang(),
                    use_whisper=self.whisper.get(), check_updates=self.updates.get())


    def test(self):
        cfg = dict(self.app.cfg, **self.values())
        self.test_result.config(text=t("testing"), fg=MUTED)

        def work():
            try:
                core.test_connection(cfg, core.CancelToken())
                msg, color = t("test_ok"), SUCCESS
            except Exception as e:
                msg, color = error_text(e), ERROR
            self.after(0, lambda: self.winfo_exists() and self.test_result.config(text=msg, fg=color))

        threading.Thread(target=work, daemon=True).start()

    def bad_key(self, values):
        """The provider whose key cannot be right, or None."""
        keys = dict(values["keys"], api=values["api_key"])
        bad = next((b for b, key in keys.items() if not storage.key_is_valid(key)), None)
        return bad and ("Anthropic" if bad == "api" else core.provider_name(bad) or backend_label(bad))

    def save(self):
        old_lang = self.app.cfg["ui_lang"]
        values = dict(self.values(), ui_lang=self.ui_lang())
        bad = self.bad_key(values)
        if bad:
            self.test_result.config(text=t("err_key_chars", name=bad), fg=ERROR)
            return
        try:
            storage.save_config(dict(self.app.cfg, **values))
        except OSError:
            self.test_result.config(text=t("settings_unreadable" if storage.config_unread() else "settings_not_saved"),
                                    fg=ERROR)
            return
        self.app.cfg.update(values)
        self.app.length_set(self.app.cfg["length"])
        self.app.set_status(t("saved_restart") if self.app.cfg["ui_lang"] != old_lang else t("saved"))
        self.destroy()


class AboutDialog(Dialog):
    def __init__(self, app):
        super().__init__(app, t("about_title"))
        png = asset("icon.png")
        if os.path.isfile(png):
            self.logo = tk.PhotoImage(file=png).subsample(8)
            tk.Label(self, image=self.logo, bg=BG).pack()
        self.label(self, APP_NAME, font=(FAMILY, 16)).pack(pady=(6, 0))
        self.label(self, t("version", v=__version__), fg=MUTED, font=SMALL).pack()
        self.label(self, t("tagline"), font=(FAMILY, 10)).pack(pady=(10, 0))
        self.label(self, f"© 2026 {AUTHOR} · {t('license_mit')}", fg=MUTED, font=SMALL).pack(pady=(2, 4))
        self.label(self, t("notice_youtube"), fg=MUTED, font=SMALL, wraplength=440).pack(pady=(0, 10))

        cols = tk.Frame(self, bg=BG)
        cols.pack(fill="x")
        left, right = tk.Frame(cols, bg=BG), tk.Frame(cols, bg=BG)
        left.pack(side="left", anchor="n", padx=(0, 28))
        right.pack(side="left", anchor="n")
        self.label(left, t("credits"), font=(FAMILY, 11)).pack(anchor="w")
        for name, lic, url in CREDITS:
            self.link(left, f"{name}  ·  {lic}", lambda u=url: webbrowser.open(u)).pack(anchor="w", pady=1)
        self.label(left, t("credits_ai"), fg=MUTED, font=SMALL, wraplength=230).pack(anchor="w", pady=(4, 0))
        self.label(right, t("shortcuts"), font=(FAMILY, 11)).grid(row=0, column=0, columnspan=2, sticky="w")
        for i, (keys, key) in enumerate(SHORTCUTS, 1):
            self.label(right, keys, fg=FG, font=SMALL).grid(row=i, column=0, sticky="w", padx=(0, 12))
            self.label(right, t(key), fg=MUTED, font=SMALL).grid(row=i, column=1, sticky="w")

        links = tk.Frame(self, bg=BG)
        links.pack(fill="x", pady=(12, 0))
        self.link(links, t("privacy"), lambda: PrivacyDialog(app)).pack(side="left")
        self.link(links, t("notices"), self.open_notices).pack(side="left", padx=14)
        self.link(links, t("open_log"), lambda: open_path(storage.log_file())).pack(side="left")
        flat_button(self, t("close"), self.destroy, primary=True).pack(pady=(14, 0), ipady=2)
        self.show()

    def open_notices(self):
        path = os.path.join(BASE_DIR, "THIRD_PARTY_NOTICES.md")
        if os.path.isfile(path):
            open_path(path)
        else:
            webbrowser.open(f"https://github.com/{GITHUB_REPO}/blob/main/THIRD_PARTY_NOTICES.md")


class PrivacyDialog(Dialog):
    def __init__(self, app):
        super().__init__(app, t("privacy"))
        self.label(self, t("privacy"), font=HEAD).pack(anchor="w")
        self.label(self, t("privacy_text", folder=storage.data_dir()), font=(FAMILY, 10),
                   wraplength=520).pack(anchor="w", pady=(8, 0))
        flat_button(self, t("close"), self.destroy, primary=True).pack(anchor="e", pady=(14, 0), ipady=2)
        self.show()


class HistoryDialog(Dialog):
    def __init__(self, app):
        super().__init__(app, t("history"))
        self.app = app
        self.items, self.error = [], ""
        try:
            self.items = storage.load_history()
        except OSError:
            self.error = t("history_unreadable")
        self.view = []
        self.label(self, t("history"), font=HEAD).pack(anchor="w")
        self.totals = self.label(self, "", fg=MUTED, font=SMALL)
        self.totals.pack(anchor="w", pady=(2, 8))
        self.query = tk.StringVar()
        search = tk.Entry(self, textvariable=self.query, bg=FIELD, fg=FG, insertbackground=FG, relief="flat",
                          font=(FAMILY, 10))
        search.pack(fill="x", ipady=5, pady=(0, 8))
        self.placeholder(search, t("search"))
        self.query.trace_add("write", lambda *a: self.fill())

        box = tk.Frame(self, bg=FIELD)
        box.pack(fill="both", expand=True)
        self.list = tk.Listbox(box, bg=FIELD, fg=FG, selectbackground=ACCENT, selectforeground="white",
                               relief="flat", highlightthickness=0, activestyle="none",
                               font=(FAMILY, 10), width=72, height=14)
        scroll = ttk.Scrollbar(box, orient="vertical", command=self.list.yview)
        self.list.config(yscrollcommand=scroll.set)
        self.list.pack(side="left", fill="both", expand=True, padx=(8, 0), pady=6)
        scroll.pack(side="right", fill="y")
        self.list.bind("<Double-Button-1>", lambda e: self.open())
        self.list.bind("<Return>", lambda e: self.open())
        self.list.bind("<Delete>", lambda e: self.delete())

        row = tk.Frame(self, bg=BG)
        row.pack(fill="x", pady=(12, 0))
        flat_button(row, t("delete"), self.delete).pack(side="left")
        flat_button(row, t("open"), self.open, primary=True).pack(side="right", ipady=2)
        flat_button(row, t("close"), self.destroy).pack(side="right", padx=(0, 6))
        self.fill()
        self.show()
        self.list.focus_set()

    def placeholder(self, entry, text):
        def show(_=None):
            if not self.query.get():
                entry.config(fg=MUTED)
                entry.insert(0, text)
                self._ph = True

        def hide(_=None):
            if getattr(self, "_ph", False):
                self._ph = False
                entry.delete(0, "end")
                entry.config(fg=FG)

        entry.bind("<FocusIn>", hide)
        entry.bind("<FocusOut>", show)
        self._ph_text = text
        show()

    def fill(self):
        q = "" if getattr(self, "_ph", False) else self.query.get().strip().lower()
        self.view = [it for it in self.items if not q or q in
                     " ".join((it.get("title", ""), it.get("channel", ""), it.get("summary", ""))).lower()]
        self.list.delete(0, "end")
        for it in self.view:
            self.list.insert("end", f"  {it['date']}   {it['title']}  ·  {it['channel']}")
        if self.view:
            self.list.selection_set(0)
        if self.error:
            self.totals.config(text=self.error, fg=ERROR)
            return
        n = len(self.items)
        used = sum(it.get("tokens", 0) for it in self.items)
        saved = sum(it.get("saved", 0) for it in self.items)
        self.totals.config(text=t("history_totals" if saved else "history_totals_plain", n=n, s=t("plural_one") if n == 1 else t("plural_s"),
                                  used=fmt(used), saved=fmt(saved)), fg=MUTED)

    def selected(self):
        sel = self.list.curselection()
        return self.view[sel[0]] if sel else None

    def open(self):
        it = self.selected()
        if it:
            self.app.show_entry(it)
            self.destroy()

    def delete(self):
        it = self.selected()
        if not it:
            return
        i = self.list.curselection()[0]
        try:
            self.items, self.error = storage.delete_history(it), ""  # the file may have newer summaries by now
        except OSError:
            self.totals.config(text=t("delete_failed"), fg=ERROR)
            return
        self.app.deleted(it)
        self.fill()
        if self.view:
            self.list.selection_clear(0, "end")
            self.list.selection_set(min(i, len(self.view) - 1))


class AskDialog(Dialog):
    def __init__(self, app, entry):
        super().__init__(app, t("ask_title"))
        self.app, self.entry, self.token = app, entry, None
        self.resizable(True, True)
        self.label(self, entry["title"], font=(FAMILY, 11), wraplength=600).pack(anchor="w")
        no_transcript = "transcript" in entry and not (entry["transcript"] or "").strip()
        self.label(self, t("ask_hint_summary" if no_transcript else "ask_hint"), fg=MUTED, font=SMALL).pack(anchor="w", pady=(2, 8))
        row = tk.Frame(self, bg=BG)
        row.pack(fill="x")
        self.question = tk.Entry(row, bg=FIELD, fg=FG, insertbackground=FG, relief="flat", font=FONT)
        self.question.pack(side="left", fill="x", expand=True, ipady=6, padx=(0, 8))
        self.question.bind("<Return>", lambda e: self.ask())
        self.btn = flat_button(row, t("ask"), self.ask, primary=True)
        self.btn.pack(side="left", ipady=3)
        self.out = tk.Text(self, bg=FIELD, fg=FG, relief="flat", wrap="word", font=(FAMILY, 10),
                           width=70, height=16, padx=12, pady=10, spacing3=4)
        self.out.pack(fill="both", expand=True, pady=(10, 0))
        self.out.tag_config("q", foreground=ACCENT)
        smooth_scroll(self.out)
        self.status = self.label(self, "", fg=MUTED, font=SMALL)
        self.status.pack(anchor="w", pady=(6, 0))
        for qa in entry.get("qa", []):
            self.append(qa["q"], qa["a"])
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.show()
        self.question.focus_set()

    def append(self, q, a):
        self.out.insert("end", q + "\n", "q")
        self.out.insert("end", a + "\n\n")
        self.out.see("end")

    def ask(self):
        q = self.question.get().strip()
        if not q or self.token:
            return
        self.token = core.CancelToken()
        self.btn.config(state="disabled")
        self.status.config(text=t("thinking"), fg=MUTED)
        token, cfg = self.token, dict(self.app.cfg)

        def work():
            try:
                if self.entry.get("transcript") is None:  # not stored: the captions are free, Whisper is not used
                    try:
                        _, self.entry["transcript"], _ = core.get_transcript(
                            self.entry["url"], lambda *a, **k: None, token, use_whisper=False, need_speech=False)
                    except core.UserError as e:
                        log.info("No transcript to ask about (%s): using the summary", e.key)
                answer, used = core.ask(self.entry, q, cfg, token)
                if isinstance(answer, core.Partial):
                    answer = f"{answer}\n{t('incomplete_answer')}"
                result = (answer, t("answer_tokens", tokens=fmt(used)), used)
            except core.Cancelled:
                return
            except Exception as e:
                result = (None, error_text(e), 0)
            self.after(0, self.done, q, *result)

        threading.Thread(target=work, daemon=True).start()

    def done(self, q, answer, msg, used):
        self.token = None
        if not self.winfo_exists():
            return
        self.btn.config(state="normal")
        self.status.config(text=msg)
        if answer:
            self.question.delete(0, "end")
            self.append(q, answer)
            self.entry.setdefault("qa", []).append({"q": q, "a": answer})
            self.entry["tokens"] = self.entry.get("tokens", 0) + used
            try:
                storage.upsert_history(self.entry)
                self.app.saved(self.entry)
            except OSError:
                self.status.config(text=t("answer_not_saved"), fg=ERROR)

    def close(self):
        if self.token:
            self.token.cancel()
        self.destroy()


class App(tk.Tk):
    def __init__(self):
        if IS_WIN:
            try:  # crisp text on high-DPI screens
                import ctypes
                ctypes.windll.shcore.SetProcessDpiAwareness(1)
            except (AttributeError, OSError):
                pass
        super().__init__()
        self.cfg = storage.load_config()
        set_language(self.cfg["ui_lang"])
        self.title(APP_NAME)
        scale = self.winfo_fpixels("1i") / 96 if IS_WIN else 1  # window size follows the screen's DPI
        self.geometry(f"{int(820 * scale)}x{int(640 * scale)}")
        self.minsize(int(560 * scale), int(380 * scale))
        self.configure(bg=BG)
        set_icon(self)
        self.report_callback_exception = lambda *exc: log.error("UI error", exc_info=exc)
        self.style()

        self.token = None  # CancelToken of the running job
        self.current = None  # history entry on screen
        self.shown_key = None  # pressing Resumir again on a video from history redoes it
        self.job = None  # what the last unfinished summary already got (see work)
        self.unsaved = {}  # video key -> summary that is not in the history file yet
        self.protocol("WM_DELETE_WINDOW", self.quit_app)

        pad = 24
        # header: brand on the left, navigation on the right
        header = tk.Frame(self, bg=BG)
        header.pack(fill="x", padx=pad, pady=(18, 0))
        png = asset("icon.png")
        if os.path.isfile(png):
            self.logo = tk.PhotoImage(file=png).subsample(max(1, round(16 / scale)))  # about 32 px
            tk.Label(header, image=self.logo, bg=BG).pack(side="left")
        tk.Label(header, text=APP_NAME, bg=BG, fg=FG, font=BRAND).pack(side="left", padx=(10, 0))
        for text, cmd in ((t("about"), self.about), (t("settings"), self.settings), (t("history"), self.history)):
            nav_link(header, text, cmd).pack(side="right", padx=(18, 0))

        # input card: link and Summarize, then the two options with their labels
        card = tk.Frame(self, bg=FIELD)
        card.pack(fill="x", padx=pad, pady=(18, 0))
        row = tk.Frame(card, bg=FIELD)
        row.pack(fill="x", padx=16, pady=(14, 10))
        self.url_var = tk.StringVar()
        self.url = tk.Entry(row, textvariable=self.url_var, bg=FIELD, fg=FG, insertbackground=FG,
                            relief="flat", bd=0, highlightthickness=0, font=BIG)
        self.url.pack(side="left", fill="x", expand=True, ipady=6, padx=(0, 12))
        self.url.bind("<Return>", lambda e: self.run())
        self.placeholder = tk.Label(row, text=t("url_placeholder"), bg=FIELD, fg=PLACEHOLDER, font=BIG, cursor="xterm")
        self.placeholder.bind("<Button-1>", lambda e: self.url.focus_set())
        self.url_var.trace_add("write", lambda *a: self.update_placeholder())
        self.btn = flat_button(row, t("summarize"), self.run, primary=True)
        self.btn.pack(side="right", ipady=5)
        opts = tk.Frame(card, bg=FIELD)
        opts.pack(fill="x", padx=16, pady=(0, 14))
        self.length_box, self.length = combo(opts, [(k, t("length_" + k)) for k in core.LENGTHS],
                                             self.cfg["length"], style="Card.TCombobox")
        self.modes = [(k, t("mode_" + k)) for k in ("normal", "visual")]
        self.mode_box, self.mode = combo(opts, self.modes, "normal", style="Card.TCombobox")  # always Standard
        self.mode_box.bind("<<ComboboxSelected>>", lambda e: self.mode_changed())
        for i, (label, box) in enumerate(((t("label_length"), self.length_box), (t("label_mode"), self.mode_box))):
            tk.Label(opts, text=label, bg=FIELD, fg=MUTED, font=SMALL).pack(side="left", padx=(24 if i else 0, 8))
            box.pack(side="left", ipady=1)

        # footer, packed before the text so it is never pushed out of view
        bottom = tk.Frame(self, bg=BG)
        bottom.pack(side="bottom", fill="x", padx=pad, pady=(10, 16))
        tk.Frame(self, bg=LINE, height=1).pack(side="bottom", fill="x", padx=pad)
        self.actions = []
        for text, cmd in ((t("export"), self.export), (t("ask"), self.ask), (t("copy"), self.copy)):
            b = pill_button(bottom, text, cmd)
            b.pack(side="right", padx=(8, 0))
            self.actions.append(b)
        self.status = tk.Label(bottom, text="", bg=BG, fg=MUTED, font=SMALL, anchor="w")
        self.status.pack(side="left")
        self.update_link = tk.Label(bottom, text="", bg=BG, fg=ACCENT, font=SMALL, cursor="hand2")
        self.suggest = tk.Label(bottom, text=t("suggest_visual"), bg=BG, fg=ACCENT, font=BOLD, cursor="hand2")
        self.suggest.bind("<Button-1>", lambda e: self.use_visual())
        self.bar = ttk.Progressbar(bottom, mode="indeterminate", length=90)

        # the summary
        body = tk.Frame(self, bg=BG)
        body.pack(fill="both", expand=True, padx=pad, pady=(18, 12))
        scroll = ttk.Scrollbar(body, orient="vertical", style="Vertical.TScrollbar")
        self.out = tk.Text(body, bg=BG, fg=FG, relief="flat", bd=0, wrap="word", font=FONT, height=1,
                           padx=4, pady=4, spacing1=2, spacing3=5, insertbackground=FG, highlightthickness=0,
                           selectbackground=RAISED_HOVER)

        def autoscroll(first, last):  # the scrollbar only shows when there is something to scroll
            if float(first) <= 0 and float(last) >= 1:
                scroll.pack_forget()
            elif not scroll.winfo_ismapped():
                scroll.pack(side="right", fill="y", before=self.out)
            scroll.set(first, last)

        self.out.config(yscrollcommand=autoscroll)
        smooth_scroll(self.out)
        scroll.config(command=self.out.yview)
        self.out.pack(side="left", fill="both", expand=True)
        self.out.tag_configure("title", font=TITLE, spacing3=2)
        self.out.tag_configure("meta", foreground=MUTED, font=(FAMILY, 10), spacing3=16)
        self.out.tag_configure("lead", font=(FAMILY, 12), spacing3=10)
        self.out.tag_configure("section", font=BOLD, foreground=ACCENT, spacing1=14, spacing3=4)
        self.out.tag_configure("bullet", lmargin1=4, lmargin2=20)
        self.out.tag_configure("note", foreground=MUTED, spacing1=10)
        self.out.tag_configure("hint", foreground=ACCENT, spacing3=14)
        self.out.tag_configure("empty", foreground=MUTED, justify="center", spacing1=4)
        self.out.tag_configure("empty_big", foreground=FG, font=BIG, justify="center", spacing1=90)
        self.show_empty()

        for seq, fn in (("<Control-l>", self.focus_url), ("<Control-s>", self.export), ("<Control-p>", self.ask),
                        ("<Control-h>", self.history), ("<Control-comma>", self.settings), ("<F1>", self.about),
                        ("<Escape>", self.cancel)):
            self.bind(seq, lambda e, f=fn: (f(), "break")[1])

        try:  # paste a link from the clipboard on start
            clip = self.clipboard_get()
            if "youtu" in clip:
                self.url.insert(0, clip.strip())
        except tk.TclError:
            pass
        self.update_placeholder()
        self.url.focus_set()
        if getattr(sys, "frozen", False):
            threading.Thread(target=self.keep_ytdlp_fresh, daemon=True).start()
        if self.cfg["check_updates"]:
            threading.Thread(target=self.look_for_update, daemon=True).start()
        threading.Thread(target=self.check_files, daemon=True).start()
        if not self.cfg["welcomed"] and not storage.config_unread():
            self.after(300, lambda: WelcomeDialog(self))

    def style(self):
        s = ttk.Style(self)
        s.theme_use("clam")
        s.configure("TCombobox", fieldbackground=FIELD, background=FIELD, foreground=FG, arrowcolor=FG,
                    bordercolor=FIELD, lightcolor=FIELD, darkcolor=FIELD, padding=4, insertcolor=FG)
        s.map("TCombobox", fieldbackground=[("readonly", FIELD)], foreground=[("readonly", FG)],
              selectbackground=[("readonly", FIELD)], selectforeground=[("readonly", FG)])
        s.configure("Card.TCombobox", fieldbackground=RAISED, background=RAISED, foreground=FG, arrowcolor=FG,
                    bordercolor=RAISED, lightcolor=RAISED, darkcolor=RAISED, padding=(8, 3))
        s.map("Card.TCombobox", fieldbackground=[("readonly", RAISED)], foreground=[("readonly", FG)],
              selectbackground=[("readonly", RAISED)], selectforeground=[("readonly", FG)],
              background=[("active", RAISED_HOVER)])
        self.option_add("*TCombobox*Listbox.background", FIELD)
        self.option_add("*TCombobox*Listbox.foreground", FG)
        self.option_add("*TCombobox*Listbox.selectBackground", ACCENT)
        s.configure("Horizontal.TProgressbar", background=ACCENT, troughcolor=FIELD, bordercolor=BG,
                    lightcolor=ACCENT, darkcolor=ACCENT)
        s.configure("Vertical.TScrollbar", background=SCROLL, troughcolor=FIELD, bordercolor=FIELD,
                    lightcolor=SCROLL, darkcolor=SCROLL, arrowcolor=MUTED, gripcount=0)
        s.map("Vertical.TScrollbar", background=[("active", SCROLL_ACTIVE)])

    def check_files(self):
        """Clean what an earlier run left behind, and tell the user about unreadable or damaged files."""
        core.clean_old_temps()
        msg = t("settings_unreadable") if storage.config_unread() else ""
        try:
            storage.load_history()
        except OSError:
            msg = msg or t("history_unreadable")
        if not msg and storage.damaged:
            msg = t("file_damaged", name=storage.damaged[-1])
        if msg:
            self.set_status(msg)

    def when_saved(self, action):
        """Run action once no summary is waiting to be saved. If one cannot be saved, the user decides."""
        for entry in list(self.unsaved.values()):
            try:
                storage.upsert_history(entry)
            except OSError:
                break
            self.saved(entry)
        if not self.unsaved:
            action()
            return
        if self.state() == "iconic":  # the question would stay hidden with the window
            self.deiconify()
        if getattr(self, "unsaved_dialog", None) and self.unsaved_dialog.winfo_exists():
            self.unsaved_dialog.destroy()
        titles = "\n".join("· " + (e.get("title") or e["url"]) for e in list(self.unsaved.values())[:5])
        self.unsaved_dialog = ChoiceDialog(
            self, t("unsaved_title"), t("unsaved_text", titles=titles),
            [(t("unsaved_retry"), lambda: self.when_saved(action)),
             (t("unsaved_close"), lambda: (self.unsaved.clear(), action()))])

    def quit_app(self):
        """Close, unless a summary would be lost and the user prefers to stay."""
        if not getattr(self, "closing", False):
            self.when_saved(self.close_now)

    def close_now(self):
        """Stop the work in progress and let it end its programs and delete its files, then close."""
        self.closing = True
        self.withdraw()
        core.cancel_all()
        self.quit_when_idle(time.monotonic() + 5)

    def quit_when_idle(self, deadline):
        if not core.idle() and time.monotonic() < deadline:
            self.after(50, self.quit_when_idle, deadline)
            return
        core.force_stop()
        self.destroy()

    # ----- small actions -----

    def set_status(self, msg):
        self.after(0, lambda: self.status.config(text=msg))

    def status_cb(self, key, **kw):
        self.set_status(t(key, **kw))

    def focus_url(self):
        self.url.focus_set()
        self.url.select_range(0, "end")

    def length_set(self, value):
        self.length_box.set(t("length_" + value))

    def update_placeholder(self):
        if self.url_var.get():
            self.placeholder.place_forget()
        else:
            self.placeholder.place(in_=self.url, x=1, rely=0.5, anchor="w")

    def update_actions(self):
        for b in self.actions:
            b.config(state="normal" if self.current else "disabled", bg=RAISED)

    def copy(self):
        it = self.current
        if not it:
            return
        self.clipboard_clear()
        note = t("incomplete") + "\n\n" if it.get("incomplete") else ""
        self.clipboard_append(f"{it['title']}\n{it['channel']} · {it['duration']} · {it['url']}\n\n{note}{it['summary']}")
        self.set_status(t("copied"))

    def about(self):
        AboutDialog(self)

    def settings(self):
        if storage.config_unread():  # they were locked before: try again before showing them
            cfg = storage.load_config()
            if storage.config_unread():
                self.set_status(t("settings_unreadable"))
                return
            self.cfg.update(cfg)
        SettingsDialog(self)

    def history(self):
        HistoryDialog(self)

    def ask(self):
        if not self.current:
            self.set_status(t("ask_first"))
            return
        AskDialog(self, self.current)

    def export(self):
        it = self.current
        if not it:
            self.set_status(t("export_first"))
            return
        name = re.sub(r'[\\/:*?"<>|]+', "", it["title"])[:80].strip() or "summary"
        path = filedialog.asksaveasfilename(parent=self, title=t("export"), initialfile=name,
                                            defaultextension=".md",
                                            filetypes=[("Markdown", "*.md"), (t("text_file"), "*.txt")])
        if not path:
            return
        md = path.lower().endswith(".md")
        lines = [("# " if md else "") + it["title"], "",
                 f"{it['channel']} · {it['duration']} · {it['url']}", "",
                 *([t("incomplete"), ""] if it.get("incomplete") else []), it["summary"]]
        if it.get("qa"):
            lines += ["", ("## " if md else "") + t("questions"), ""]
            for qa in it["qa"]:
                lines += [("**" + qa["q"] + "**") if md else qa["q"], qa["a"], ""]
        try:
            with open(path, "w", encoding="utf-8") as f:
                f.write("\n".join(lines).rstrip() + "\n")
        except OSError as e:
            log.warning("Could not export: %s", e)
            ChoiceDialog(self, t("export_failed"), t("export_failed_text", name=os.path.basename(path),
                                                     detail=e.strerror or str(e)), [(t("export_again"), self.export)])
            return
        self.set_status(t("exported", name=os.path.basename(path)))

    def keep_ytdlp_fresh(self):
        """Daily yt-dlp update, whatever the update-notice setting: YouTube breaks old versions."""
        core.clean_old_updates()
        if core.update_ytdlp() and "yt_dlp" not in sys.modules:
            core.activate_ytdlp()  # nothing has used yt-dlp yet: switch to the new one now

    def look_for_update(self):
        found = core.check_update()
        if found:
            self.after(0, lambda: self.show_update(found))

    def show_update(self, update):
        self.update_link.config(text=t("update_available", v=update["version"]))
        self.update_link.bind("<Button-1>", lambda e: self.offer_update(update))
        self.update_link.pack(side="left", padx=(10, 0))

    def offer_update(self, update):
        if getattr(self, "updating", False):
            return
        if not (core.can_self_update() and update.get("asset_url")):
            webbrowser.open(update["page"])  # running from source, or no installer attached
            return
        mb = f"{update['size'] / 1_000_000:.0f}" if update.get("size") else "?"
        ChoiceDialog(self, t("update_title", v=update["version"]), t("update_text", v=update["version"], mb=mb),
                     [(t("update_now"), lambda: self.start_update(update)),
                      (t("update_notes"), lambda: webbrowser.open(update["page"]))])

    def start_update(self, update):
        if self.token:
            self.set_status(t("update_busy"))
            return
        self.updating = True
        self.update_link.pack_forget()
        self.set_status(t("update_downloading", pct=0))

        def work():
            try:
                path = core.download_update(update, lambda pct: self.status_cb("update_downloading", pct=pct),
                                            core.CancelToken())
            except Exception as e:
                self.after(0, self.update_failed, error_text(e))
                return
            self.after(0, self.finish_update, path)

        threading.Thread(target=work, daemon=True).start()

    def update_failed(self, msg):
        self.updating = False
        self.status.config(text=msg)
        self.update_link.pack(side="left", padx=(10, 0))

    def finish_update(self, path):
        if self.unsaved:  # settle it before the installer starts and waits for the app to close
            self.update_failed(t("unsaved_title"))
        self.when_saved(lambda: self.start_installer(path))

    def start_installer(self, path):
        self.updating = True
        self.update_link.pack_forget()
        self.status.config(text=t("update_installing"))
        try:
            core.install_update(path)
        except OSError as e:
            log.exception("Could not start the installer")
            self.update_failed(t("err_update_start", detail=str(e)[:200]))
            return
        self.after(400, self.quit_app)  # the installer waits for the app to close, then reopens it

    # ----- summarizing -----

    def show_text(self, text):
        self.out.delete("1.0", "end")
        self.out.insert("1.0", text)
        self.out.see("1.0")

    def show_empty(self):
        self.out.delete("1.0", "end")
        self.out.insert("end", t("empty_title") + "\n", "empty_big")
        self.out.insert("end", t("empty_sub"), "empty")
        self.update_actions()

    def render_summary(self, it):
        """Title, meta and the summary with its sections and bullets styled."""
        o = self.out
        o.delete("1.0", "end")
        if it.get("incomplete"):
            o.insert("end", t("incomplete") + "\n", "hint")
        if it.get("visual_hint") and it.get("mode", "normal") == "normal":
            o.insert("end", t("hint_visual") + "\n", "hint")
        o.insert("end", it["title"] + "\n", "title")
        meta = " · ".join(x for x in (it.get("channel"), it.get("duration"),
                                      t("mode_visual") if it.get("mode") == "visual" else "") if x)
        o.insert("end", meta + "\n", "meta")
        lines = [ln.rstrip() for ln in it["summary"].strip().splitlines()]
        for i, ln in enumerate(lines):
            s = ln.strip()
            if not s:
                continue
            if s.startswith("•"):
                tag = "bullet"
            elif i == 0:
                tag = "lead"
            elif s.isupper() and len(s) < 80:
                tag = "section"
            elif s.lower().startswith(("nota", "note")) and i == len(lines) - 1:
                tag = "note"
            else:
                tag = None
            o.insert("end", s + "\n", tag)
        o.see("1.0")

    def show_entry(self, it, msg=None):
        self.url.delete(0, "end")
        self.url.insert(0, it["url"])
        self.current, self.shown_key = it, it["key"]
        self.render_summary(it)
        self.update_actions()
        self.status.config(text=msg or t("from_history", date=it["date"]))
        if it.get("visual_hint") and it.get("mode", "normal") == "normal":
            self.show_suggest()
        else:
            self.suggest.pack_forget()

    def show_suggest(self):
        self.suggest.pack(side="left", padx=(10, 0))

    def mode_changed(self):
        if self.mode() == "visual":
            self.set_status(t("mode_visual_hint"))

    def set_mode(self, mode):
        self.mode_box.set(dict(self.modes)[mode])

    def use_visual(self):
        """Summarize the video on screen (or in the link field) again in Visual mode."""
        self.suggest.pack_forget()
        self.set_mode("visual")
        if self.current and not self.url.get().strip():
            self.url.insert(0, self.current["url"])
        self.shown_key = core.video_key(self.url.get().strip())  # redo even if it is in the history
        self.run()

    def busy(self, on):
        self.btn.config(text=t("cancel") if on else t("summarize"), command=self.cancel if on else self.run)
        if on:
            self.bar.pack(side="left", padx=(12, 0))
            self.bar.start(12)
        else:
            self.bar.stop()
            self.bar.pack_forget()

    def run(self, pre=None, force=False):
        """pre: (info, text, segments) already fetched; force: skip the little-speech check."""
        link = self.url.get().strip()
        if not link or self.token:
            return
        key, mode = core.video_key(link), self.mode()
        try:
            history = storage.load_history()
        except OSError:  # unreadable now: summarize anyway
            history = []
        cached = next((it for it in history if it.get("key") == key), None)
        # already summarized: free, unless asked again. A Visual summary also serves Normal.
        if cached and self.shown_key != key and (mode == "normal" or cached.get("mode") == "visual"):
            self.show_entry(cached, t("already_saved"))
            return
        # What an earlier attempt already got (transcript, frames, finished parts) is used again, so that
        # trying again after an error does not repeat Whisper or pay twice.
        if not self.job or self.job["key"] != key:
            self.job = {"key": key, "pre": {}, "whisper": self.cfg["use_whisper"], "frames": None, "parts": {}}
        if self.cfg["use_whisper"] and not self.job["whisper"]:  # turned on since: it may hear what was missing
            self.job["pre"] = {m: p for m, p in self.job["pre"].items() if len(p[1]) >= 200}
        self.job["whisper"] = self.cfg["use_whisper"]
        if pre:
            self.job["pre"][mode] = pre
        self.token = core.CancelToken()
        self.suggest.pack_forget()
        self.busy(True)
        self.status_cb("st_checking")
        threading.Thread(target=self.work, args=(link, key, self.length(), mode, self.job, force, self.token),
                         daemon=True).start()

    @staticmethod
    def login_state(cfg):
        """(program, kind, signed in) for Claude Code or Codex. Slow: not for the interface thread."""
        if cfg["backend"] == "cli":
            exe = core.find_claude(cfg["claude_path"])
            return exe, "claude", core.cli_logged_in(exe) if exe else None
        if cfg["backend"] == "codex":
            exe = core.find_codex(cfg.get("codex_path", ""))
            return exe, "codex", core.codex_logged_in(exe) if exe else None
        return None, "", True

    def not_ready(self, token, missing=None, login=None, force=False):
        """The AI is not set up or not signed in: open what solves it. What is on screen stays."""
        if token is not self.token:
            return
        self.token = None
        self.busy(False)
        if missing:
            self.status.config(text=t(missing[0], **missing[1]))
            SettingsDialog(self)
        else:
            self.ask_login(*login, lambda: self.run(force=force))

    def ask_login(self, exe, kind, then):
        self.status.config(text=t("err_cli_login" if kind == "claude" else "err_codex_login"))
        LoginDialog(self, exe, on_done=then, kind=kind)

    def begin(self, token):
        """The AI is ready: clear the screen for the new summary."""
        if token is self.token:
            self.out.delete("1.0", "end")
            self.current = None
            self.update_actions()

    def cancel(self):
        if self.token:
            self.token.cancel()
            self.token = None
            self.busy(False)
            if not self.current:
                self.show_empty()
            self.status.config(text=t("cancelled"))

    def work(self, link, key, length, mode, job, force, token):
        t0 = time.time()
        cfg = dict(self.cfg)
        visual = mode == "visual"
        login = None
        try:
            missing = core.missing_setup(cfg)
            if missing:
                self.after(0, lambda: self.not_ready(token, missing=missing))
                return
            exe, kind, signed_in = self.login_state(cfg)
            token.check()
            if signed_in is False:
                self.after(0, lambda: self.not_ready(token, login=(exe, kind), force=force))
                return
            self.after(0, self.begin, token)
            pre = job["pre"].get(mode) or next((p for p in job["pre"].values() if len(p[1]) >= 200), None)
            if not pre:
                pre = core.get_transcript(link, self.status_cb, token, cfg["use_whisper"], need_speech=not visual)
                job["pre"][mode] = pre
            info, text, segments = pre
            if not visual and not force and core.speech_is_sparse(text, info.get("duration")):
                self.after(0, self.offer_visual, token, pre)
                return
            if visual and job["frames"] is None:
                job["frames"] = core.get_frames(link, info.get("duration"), self.status_cb, token)
            frames = job["frames"] if visual else None
            summary, tokens = core.summarize(info, text, cfg, length, token, self.status_cb,
                                             frames=frames, segments=segments, done=job["parts"])
            summary, hint = (summary, False) if visual else core.split_visual_hint(summary)
            saved = core.estimated_savings(cfg["backend"])
            entry = {"key": key, "url": link, "title": info.get("title") or "",
                     "channel": info.get("channel") or info.get("uploader") or "",
                     "duration": info.get("duration_string") or "", "date": time.strftime("%d/%m/%Y %H:%M"),
                     "model": core.model_label(cfg), "provider": cfg["backend"], "length": length, "mode": mode, "visual_hint": hint,
                     "tokens": tokens, "saved": saved, "summary": str(summary), "transcript": text, "qa": []}
            if isinstance(summary, core.Partial):
                entry["incomplete"] = True
            secs = f"{time.time() - t0:.0f}"
            name = ("done_visual" if visual else "done") + ("" if saved else "_plain")
            msg = t(name, secs=secs, tokens=fmt(tokens), frames=len(frames or ()), saved=fmt(saved))
            result = (entry, None, msg)
        except core.Cancelled:
            return
        except Exception as e:
            result = (None, error_text(e), t("failed"))
            if isinstance(e, core.UserError) and e.key in ("err_cli_login", "err_codex_login") and exe:
                login = exe, kind
            if isinstance(e, core.UserError) and e.key == "err_no_captions":
                self.after(0, lambda: self.after_idle(self.show_suggest))
        self.after(0, self.done, token, *result, login)

    def offer_visual(self, token, pre):
        """The video has almost no speech: ask before spending tokens on a thin summary."""
        if token is not self.token:  # cancelled meanwhile
            return
        self.token = None
        self.busy(False)
        self.set_status(t("sparse_title"))
        ChoiceDialog(self, t("sparse_title"), t("sparse_text"),
                     [(t("sparse_visual"), lambda: (self.set_mode("visual"), self.run(pre=pre))),
                      (t("sparse_normal"), lambda: self.run(pre=pre, force=True))])

    def done(self, token, entry, error, msg, login=None):
        if token is not self.token:  # cancelled meanwhile
            return
        self.token = None
        self.busy(False)
        if entry:
            self.job = None
            self.show_entry(entry, msg)  # on screen first: whatever happens when saving, it is not lost
            self.unsaved[entry["key"]] = entry
            self.save_entry(entry, msg)
        else:
            self.current = None
            self.update_actions()
            self.show_text(error)
            self.status.config(text=msg)
            if login:
                self.ask_login(*login, self.run)

    SAVE_TRIES, SAVE_PAUSE = 5, 1500  # ms

    def save_entry(self, entry, msg, tries=SAVE_TRIES):
        """Save a summary to the history, trying again for a few seconds if the file is locked."""
        if self.unsaved.get(entry["key"]) is not entry:  # saved meanwhile, or there is a newer one
            if self.current is entry:
                self.status.config(text=msg)
            return
        try:
            storage.upsert_history(entry)
            self.saved(entry)
            text = msg if tries < self.SAVE_TRIES else None
        except OSError:
            text = t("save_retrying") if tries > 1 else t("save_failed")
            if tries > 1:
                self.after(self.SAVE_PAUSE, self.save_entry, entry, msg, tries - 1)
        if text and self.current is entry:
            self.status.config(text=text)

    def saved(self, entry):
        """entry is in the history file now. Another summary of the same video may still be waiting."""
        if self.unsaved.get(entry.get("key")) is entry:
            del self.unsaved[entry["key"]]

    def deleted(self, entry):
        """The user deleted entry (a copy read from the file) from the history: closing must not save it again."""
        waiting = self.unsaved.get(entry.get("key"))
        if waiting and waiting["summary"] == entry.get("summary"):
            del self.unsaved[entry["key"]]


_instance_lock = None  # keeps the single-instance mutex alive while the app runs
_waiting_lock = None  # the same for the one start that may wait for the previous instance to end

CLOSING_WAIT = 15  # seconds; closing takes 5 at most, plus ending the programs in use


def show_open_window():
    """Bring the window of the app that is already open to the front. False if it has none to show: it is
    closing (its window is hidden; a minimized one is not) or still starting."""
    import ctypes
    u32 = ctypes.windll.user32
    u32.FindWindowExW.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_wchar_p]
    # Only Tk windows: an Explorer one may have the same title. A hung instance may have left a hidden one.
    hwnd = u32.FindWindowExW(None, None, "TkTopLevel", APP_NAME)
    while hwnd and not u32.IsWindowVisible(hwnd):
        hwnd = u32.FindWindowExW(None, hwnd, "TkTopLevel", APP_NAME)
    if not hwnd:
        return False
    u32.ShowWindow(hwnd, 9)  # SW_RESTORE
    u32.SetForegroundWindow(hwnd)
    return True


def already_running():
    """On Windows, True if Shin Video Summary is already open; that window is brought to the front. If the
    other one is closing, wait for it to end and start normally. Only one start waits: two copies at once
    would overwrite each other's history, so the rest count as already running."""
    global _instance_lock, _waiting_lock
    if not IS_WIN:
        return False
    try:
        import ctypes
        k32 = ctypes.windll.kernel32
        k32.CreateMutexW.restype = ctypes.c_void_p
        k32.CloseHandle.argtypes = [ctypes.c_void_p]
        deadline = time.monotonic() + CLOSING_WAIT
        while True:
            _instance_lock = k32.CreateMutexW(None, False, "Local\\" + APP_ID)
            if k32.GetLastError() != 183:  # ERROR_ALREADY_EXISTS
                if _waiting_lock:
                    k32.CloseHandle(_waiting_lock)
                    _waiting_lock = None
                return False
            if show_open_window():
                return True
            if not _waiting_lock:
                lock = k32.CreateMutexW(None, False, "Local\\" + APP_ID + ".waiting")
                if k32.GetLastError() == 183:
                    k32.CloseHandle(lock)
                    return True
                _waiting_lock = lock
            if time.monotonic() > deadline:  # it hangs with no window: do not leave the user without the app
                return False  # and keep _waiting_lock, so that no other start does the same
            k32.CloseHandle(_instance_lock)  # an open handle would keep the mutex alive
            time.sleep(0.1)
    except (AttributeError, OSError):
        return False


def main():
    if already_running():
        return
    storage.setup_logging()
    try:
        storage.migrate_legacy()
    except OSError:
        log.exception("Migration failed")
    log.info("%s %s starting", APP_NAME, __version__)
    if getattr(sys, "frozen", False):
        log.info("yt-dlp %s", core.activate_ytdlp())
    if IS_WIN:  # own taskbar button and icon, also when run with python.exe from source
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)
        except (AttributeError, OSError):
            pass
    App().mainloop()
