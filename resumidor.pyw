"""Resumidor: paste a YouTube link, get a summary.

Captions via yt-dlp (no video download); falls back to faster-whisper when a
video has no captions. The summary comes from Claude, through either the
Claude Code CLI in a lean mode (no tools, no MCP, no plugins) or the
Anthropic API with the user's own key.
"""
import base64
import ctypes
import ctypes.wintypes as wt
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import tkinter as tk
import urllib.error
import urllib.request
import webbrowser
from tkinter import filedialog, ttk

__version__ = "1.2.0"
AUTHOR = "VitomDev"
BASE_DIR = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
CONFIG_DIR = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), "Resumidor")
CONFIG_FILE = os.path.join(CONFIG_DIR, "config.json")
HISTORY_FILE = os.path.join(CONFIG_DIR, "history.json")
HISTORY_MAX = 500
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

# Token-savings estimate. A regular Claude Code session loads its whole context (system prompt,
# tools, MCP servers, plugins) before doing anything: ~98k tokens in a one-line test with a
# default setup. Resumidor's lean CLI call loads ~1.4k; the API call has no such overhead.
# Saved = what that context would have cost minus what this run's overhead cost. It is a
# conservative floor: a regular session also spends tokens fetching and reading the video page.
FULL_SESSION_OVERHEAD = 98_000
LEAN_OVERHEAD = {"cli": 1_400, "api": 0}

MODELS = {  # label -> (Claude Code alias, API model id)
    "Haiku (rápido y barato)": ("haiku", "claude-haiku-5-5"),
    "Sonnet (equilibrado)": ("sonnet", "claude-sonnet-5-5"),
    "Opus (máxima calidad)": ("opus", "claude-opus-5-5"),
}
DEFAULTS = {"backend": "cli", "model": "Haiku (rápido y barato)", "claude_path": "", "api_key": ""}

PROMPT = (
    "Eres un asistente que resume vídeos a partir de su transcripción automática "
    "(puede tener errores de reconocimiento; corrígelos por contexto). "
    "Escribe en español, en texto plano sin markdown (nada de #, ** ni tablas). Estructura:\n"
    "1) Una línea con la idea o respuesta principal del vídeo.\n"
    "2) Bloques con un título corto en MAYÚSCULAS y viñetas '• ', siguiendo el orden del vídeo, "
    "con los datos, ejemplos y consejos concretos.\n"
    "3) Si hay publicidad o autopromoción, una línea final 'Ojo:' indicando dónde y qué es.\n"
    "Sé fiel al contenido: no añadas opiniones ni información externa."
)

CREDITS = [
    ("yt-dlp", "Unlicense", "https://github.com/yt-dlp/yt-dlp"),
    ("faster-whisper", "MIT", "https://github.com/SYSTRAN/faster-whisper"),
    ("CTranslate2", "MIT", "https://github.com/OpenNMT/CTranslate2"),
    ("Python y Tkinter", "PSF", "https://www.python.org"),
    ("Claude, de Anthropic (resúmenes)", "Servicio", "https://www.anthropic.com"),
]


# ---------- config (API key encrypted with Windows DPAPI) ----------

class _Blob(ctypes.Structure):
    _fields_ = [("cbData", wt.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]


def _dpapi(data, encrypt):
    fn = ctypes.windll.crypt32.CryptProtectData if encrypt else ctypes.windll.crypt32.CryptUnprotectData
    buf = ctypes.create_string_buffer(data, len(data))
    src, dst = _Blob(len(data), buf), _Blob()
    if not fn(ctypes.byref(src), None, None, None, None, 0, ctypes.byref(dst)):
        raise OSError("DPAPI failed")
    out = ctypes.string_at(dst.pbData, dst.cbData)
    ctypes.windll.kernel32.LocalFree(dst.pbData)
    return out


def load_config():
    cfg = dict(DEFAULTS)
    try:
        with open(CONFIG_FILE, encoding="utf-8") as f:
            cfg.update(json.load(f))
        if cfg.get("api_key"):
            cfg["api_key"] = _dpapi(base64.b64decode(cfg["api_key"]), False).decode()
    except (OSError, ValueError):
        cfg["api_key"] = ""
    if cfg["model"] not in MODELS:
        cfg["model"] = DEFAULTS["model"]
    return cfg


def save_config(cfg):
    os.makedirs(CONFIG_DIR, exist_ok=True)
    data = dict(cfg)
    if data.get("api_key"):
        data["api_key"] = base64.b64encode(_dpapi(data["api_key"].encode(), True)).decode()
    with open(CONFIG_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)


# ---------- history ----------

def fmt(n):
    return f"{n:,}".replace(",", ".")


def video_key(link):
    """Stable key for a YouTube link (its video id), so the same video is found in any URL form."""
    m = re.search(r"(?:v=|youtu\.be/|shorts/|embed/|live/)([\w-]{11})", link)
    return m.group(1) if m else link.strip()


def load_history():
    try:
        with open(HISTORY_FILE, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return []


def save_history(items):
    os.makedirs(CONFIG_DIR, exist_ok=True)
    tmp = HISTORY_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(items[:HISTORY_MAX], f, ensure_ascii=False, indent=1)
    os.replace(tmp, HISTORY_FILE)


# ---------- transcript ----------

def find_claude(custom=""):
    if custom and os.path.isfile(custom):
        return custom
    exe = shutil.which("claude")
    if exe:
        return exe
    home = os.path.expanduser("~")
    local = os.environ.get("LOCALAPPDATA", "")
    candidates = [os.path.join(home, ".local", "bin", "claude.exe")]
    candidates += glob.glob(os.path.join(local, "Claude-Data", "*", "claude-code", "*", "*", "claude.exe"))
    candidates += glob.glob(os.path.join(local, "Packages", "Claude_*", "LocalCache", "Local",
                                         "Claude-Data", "*", "claude-code", "*", "*", "claude.exe"))
    candidates = [c for c in candidates if os.path.isfile(c)]
    return max(candidates, key=os.path.getmtime) if candidates else None


def pick_track(info):
    """Prefer human captions, then auto captions, in the video's own language."""
    lang = (info.get("language") or "").split("-")[0]
    for pool in (info.get("subtitles") or {}, info.get("automatic_captions") or {}):
        keys = [k for k in pool if k != "live_chat"]
        orig = [k for k in keys if k.endswith("-orig")]
        same = [k for k in keys if lang and k.split("-")[0] == lang]
        for k in orig + same + keys[:1]:
            fmt = next((f for f in pool[k] if f.get("ext") == "json3"), None)
            if fmt:
                return fmt["url"]
    return None


def captions_text(ydl, url):
    data = json.loads(ydl.urlopen(url).read().decode("utf-8"))
    parts = ["".join(s.get("utf8", "") for s in ev.get("segs", [])) for ev in data.get("events", [])]
    return re.sub(r"\s+", " ", " ".join(parts)).strip()


def whisper_text(ydl_cls, video_url, status):
    from faster_whisper import WhisperModel
    tmp = tempfile.mkdtemp(prefix="resumidor_")
    try:
        status("Descargando audio…")
        opts = {"quiet": True, "no_warnings": True, "format": "bestaudio",
                "outtmpl": os.path.join(tmp, "a.%(ext)s")}
        with ydl_cls(opts) as ydl:
            ydl.download([video_url])
        audio = glob.glob(os.path.join(tmp, "a.*"))[0]
        status("Transcribiendo con Whisper…")
        try:
            model = WhisperModel("large-v3-turbo", device="cuda", compute_type="float16")
            segs, _ = model.transcribe(audio, vad_filter=True)
            return " ".join(s.text.strip() for s in segs)
        except Exception:
            model = WhisperModel("small", device="cpu", compute_type="int8")
            segs, _ = model.transcribe(audio, vad_filter=True)
            return " ".join(s.text.strip() for s in segs)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def get_transcript(video_url, status):
    from yt_dlp import YoutubeDL
    status("Leyendo vídeo…")
    with YoutubeDL({"quiet": True, "no_warnings": True, "skip_download": True}) as ydl:
        info = ydl.extract_info(video_url, download=False)
        track = pick_track(info)
        text = captions_text(ydl, track) if track else ""
    if len(text) < 200:
        text = whisper_text(YoutubeDL, video_url, status)
    return info, text


# ---------- summary ----------

def build_input(info, text):
    return (f"Título: {info.get('title')}\nCanal: {info.get('channel') or info.get('uploader')}\n"
            f"Duración: {info.get('duration_string')}\nDescripción: {(info.get('description') or '')[:800]}\n\n"
            f"TRANSCRIPCIÓN:\n{text}")


def summarize_cli(content, claude, model):
    env = dict(os.environ, ENABLE_CLAUDEAI_MCP_SERVERS="false")
    cmd = [claude, "-p", "--model", model, "--tools", "", "--strict-mcp-config",
           "--setting-sources", "project", "--no-session-persistence",
           "--system-prompt", PROMPT, "--output-format", "json"]
    r = subprocess.run(cmd, input=content.encode("utf-8"), capture_output=True,
                       env=env, cwd=tempfile.gettempdir(), creationflags=NO_WINDOW)
    out = r.stdout.decode("utf-8", "replace")
    try:
        data = json.loads(out)
    except ValueError:
        raise RuntimeError((r.stderr.decode("utf-8", "replace") or out).strip()[:500] or "Claude Code no respondió")
    if data.get("is_error"):
        raise RuntimeError(data.get("result") or "Error de Claude Code")
    u = data.get("usage", {})
    tokens = sum(u.get(k, 0) for k in ("input_tokens", "cache_creation_input_tokens",
                                       "cache_read_input_tokens", "output_tokens"))
    return data.get("result", "").strip(), tokens


def summarize_api(content, api_key, model):
    body = json.dumps({"model": model, "max_tokens": 4000, "system": PROMPT,
                       "messages": [{"role": "user", "content": content}]}).encode("utf-8")
    req = urllib.request.Request("https://api.anthropic.com/v1/messages", data=body, headers={
        "x-api-key": api_key, "anthropic-version": "2023-06-01", "content-type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=300) as r:
            data = json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        try:
            msg = json.loads(e.read().decode("utf-8"))["error"]["message"]
        except Exception:
            msg = str(e)
        raise RuntimeError(f"API de Anthropic: {msg}")
    text = "".join(b.get("text", "") for b in data.get("content", []) if b.get("type") == "text")
    u = data.get("usage", {})
    return text.strip(), u.get("input_tokens", 0) + u.get("output_tokens", 0)


# ---------- UI ----------

BG, FG, MUTED, ACCENT, FIELD = "#16161a", "#e8e8ea", "#8a8a93", "#d97757", "#222228"
FONT, SMALL = ("Segoe UI", 11), ("Segoe UI", 9)


def flat_button(parent, text, command, primary=False):
    return tk.Button(parent, text=text, command=command, relief="flat", cursor="hand2",
                     bg=ACCENT if primary else parent["bg"], fg="white" if primary else MUTED,
                     activebackground="#c4664a" if primary else parent["bg"],
                     activeforeground="white" if primary else FG,
                     font=("Segoe UI Semibold", 10) if primary else SMALL, padx=12 if primary else 6)


class Dialog(tk.Toplevel):
    def __init__(self, master, title):
        super().__init__(master, bg=BG, padx=20, pady=18)
        self.title(title)
        self.resizable(False, False)
        self.transient(master)
        icon = os.path.join(BASE_DIR, "assets", "icon.ico")
        if os.path.isfile(icon):
            self.iconbitmap(icon)
        self.bind("<Escape>", lambda e: self.destroy())

    def show(self):
        self.update_idletasks()
        m = self.master
        x = m.winfo_rootx() + (m.winfo_width() - self.winfo_width()) // 2
        y = m.winfo_rooty() + (m.winfo_height() - self.winfo_height()) // 3
        self.geometry(f"+{x}+{y}")
        self.grab_set()
        self.focus_set()

    def label(self, text, **kw):
        kw.setdefault("fg", FG)
        kw.setdefault("font", FONT)
        return tk.Label(self, text=text, bg=BG, anchor="w", justify="left", **kw)


class SettingsDialog(Dialog):
    def __init__(self, app):
        super().__init__(app, "Ajustes")
        self.app = app
        cfg = app.cfg
        self.backend = tk.StringVar(value=cfg["backend"])
        self.model = tk.StringVar(value=cfg["model"])
        self.path = tk.StringVar(value=cfg["claude_path"])
        self.key = tk.StringVar(value=cfg["api_key"])

        self.label("Conexión con Claude", font=("Segoe UI Semibold", 12)).grid(row=0, column=0, columnspan=3, sticky="w")
        opts = dict(bg=BG, fg=FG, selectcolor=FIELD, activebackground=BG, activeforeground=FG,
                    font=FONT, anchor="w", command=self.refresh)
        tk.Radiobutton(self, text="Claude Code (tu suscripción)", variable=self.backend, value="cli",
                       **opts).grid(row=1, column=0, columnspan=3, sticky="w", pady=(10, 0))
        self.path_entry = self.entry(self.path, 2)
        self.browse = flat_button(self, "Buscar…", self.pick_exe)
        self.browse.grid(row=2, column=2, padx=(6, 0))
        self.detected = self.label("", fg=MUTED, font=SMALL)
        self.detected.grid(row=3, column=0, columnspan=3, sticky="w", padx=(24, 0))

        tk.Radiobutton(self, text="Clave de la API de Anthropic", variable=self.backend, value="api",
                       **opts).grid(row=4, column=0, columnspan=3, sticky="w", pady=(12, 0))
        self.key_entry = self.entry(self.key, 5, show="•")
        self.get_key = flat_button(self, "Conseguir clave",
                                   lambda: webbrowser.open("https://console.anthropic.com/settings/keys"))
        self.get_key.grid(row=5, column=2, padx=(6, 0))
        self.label("Se guarda cifrada en este equipo (Windows DPAPI).", fg=MUTED, font=SMALL).grid(
            row=6, column=0, columnspan=3, sticky="w", padx=(24, 0))

        self.label("Modelo", font=("Segoe UI Semibold", 12)).grid(row=7, column=0, sticky="w", pady=(16, 6))
        combo = ttk.Combobox(self, textvariable=self.model, values=list(MODELS), state="readonly", width=28)
        combo.grid(row=8, column=0, columnspan=2, sticky="w", padx=(24, 0))

        row = tk.Frame(self, bg=BG)
        row.grid(row=9, column=0, columnspan=3, sticky="e", pady=(18, 0))
        flat_button(row, "Cancelar", self.destroy).pack(side="left", padx=(0, 6))
        flat_button(row, "Guardar", self.save, primary=True).pack(side="left", ipady=2)
        self.refresh()
        self.show()

    def entry(self, var, row, **kw):
        e = tk.Entry(self, textvariable=var, bg=FIELD, fg=FG, insertbackground=FG, relief="flat",
                     font=("Segoe UI", 10), width=42, disabledbackground="#1c1c21", **kw)
        e.grid(row=row, column=0, columnspan=2, sticky="we", padx=(24, 0), pady=(4, 0), ipady=4)
        return e

    def pick_exe(self):
        f = filedialog.askopenfilename(parent=self, title="Selecciona claude.exe",
                                       filetypes=[("claude.exe", "claude.exe"), ("Ejecutables", "*.exe")])
        if f:
            self.path.set(f)
            self.refresh()

    def refresh(self):
        cli = self.backend.get() == "cli"
        for w in (self.path_entry, self.browse):
            w.config(state="normal" if cli else "disabled")
        for w in (self.key_entry, self.get_key):
            w.config(state="disabled" if cli else "normal")
        found = find_claude(self.path.get().strip())
        if found and len(found) > 60:
            found = found[:22] + "…" + found[-36:]
        self.detected.config(text=("Detectado: " + found) if found else
                             "No encontrado. Instala Claude Code o indica dónde está claude.exe.")

    def save(self):
        self.app.cfg.update(backend=self.backend.get(), model=self.model.get(),
                            claude_path=self.path.get().strip(), api_key=self.key.get().strip())
        save_config(self.app.cfg)
        self.app.set_status("Ajustes guardados.")
        self.destroy()


class AboutDialog(Dialog):
    def __init__(self, app):
        super().__init__(app, "Acerca de Resumidor")
        png = os.path.join(BASE_DIR, "assets", "icon.png")
        if os.path.isfile(png):
            self.logo = tk.PhotoImage(file=png).subsample(8)
            tk.Label(self, image=self.logo, bg=BG).pack()
        self.label("Resumidor", font=("Segoe UI Semibold", 16)).pack(pady=(6, 0))
        self.label(f"Versión {__version__}", fg=MUTED, font=SMALL).pack()
        self.label("Resume vídeos de YouTube a partir de su transcripción.", font=("Segoe UI", 10)).pack(pady=(10, 0))
        self.label(f"© 2026 {AUTHOR} · Licencia MIT NON-AI", fg=MUTED, font=SMALL).pack(pady=(2, 12))

        self.label("Créditos", font=("Segoe UI Semibold", 11)).pack(anchor="w")
        for name, lic, url in CREDITS:
            line = tk.Label(self, text=f"{name}  ·  {lic}", bg=BG, fg=ACCENT, font=SMALL, cursor="hand2")
            line.pack(anchor="w", pady=1)
            line.bind("<Button-1>", lambda e, u=url: webbrowser.open(u))
        flat_button(self, "Cerrar", self.destroy, primary=True).pack(pady=(14, 0), ipady=2)
        self.show()


class HistoryDialog(Dialog):
    def __init__(self, app):
        super().__init__(app, "Historial")
        self.app = app
        self.items = load_history()
        self.resizable(True, True)

        self.label("Historial", font=("Segoe UI Semibold", 12)).pack(anchor="w")
        self.totals = self.label("", fg=MUTED, font=SMALL)
        self.totals.pack(anchor="w", pady=(2, 10))

        box = tk.Frame(self, bg=FIELD)
        box.pack(fill="both", expand=True)
        self.list = tk.Listbox(box, bg=FIELD, fg=FG, selectbackground=ACCENT, selectforeground="white",
                               relief="flat", highlightthickness=0, activestyle="none",
                               font=("Segoe UI", 10), width=70, height=14)
        scroll = ttk.Scrollbar(box, orient="vertical", command=self.list.yview)
        self.list.config(yscrollcommand=scroll.set)
        self.list.pack(side="left", fill="both", expand=True, padx=(8, 0), pady=6)
        scroll.pack(side="right", fill="y")
        self.list.bind("<Double-Button-1>", lambda e: self.open())
        self.list.bind("<Return>", lambda e: self.open())
        self.list.bind("<Delete>", lambda e: self.delete())

        row = tk.Frame(self, bg=BG)
        row.pack(fill="x", pady=(12, 0))
        flat_button(row, "Borrar", self.delete).pack(side="left")
        flat_button(row, "Abrir", self.open, primary=True).pack(side="right", ipady=2)
        flat_button(row, "Cerrar", self.destroy).pack(side="right", padx=(0, 6))
        self.fill()
        self.show()
        self.list.focus_set()

    def fill(self):
        self.list.delete(0, "end")
        for it in self.items:
            self.list.insert("end", f"  {it['date']}   {it['title']}  ·  {it['channel']}")
        if self.items:
            self.list.selection_set(0)
        saved = sum(it.get("saved", 0) for it in self.items)
        used = sum(it.get("tokens", 0) for it in self.items)
        n = len(self.items)
        self.totals.config(text=f"{n} resumen{'' if n == 1 else 'es'} · {fmt(used)} tokens usados · "
                                f"~{fmt(saved)} ahorrados frente a una sesión normal de Claude (estimado)")

    def selected(self):
        sel = self.list.curselection()
        return sel[0] if sel else None

    def open(self):
        i = self.selected()
        if i is not None:
            self.app.show_entry(self.items[i])
            self.destroy()

    def delete(self):
        i = self.selected()
        if i is None:
            return
        del self.items[i]
        save_history(self.items)
        self.fill()
        if self.items:
            self.list.selection_clear(0, "end")
            self.list.selection_set(min(i, len(self.items) - 1))


class App(tk.Tk):
    def __init__(self):
        try:  # crisp text on high-DPI screens
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except (AttributeError, OSError):
            pass
        super().__init__()
        self.title("Resumidor")
        scale = self.winfo_fpixels("1i") / 96  # window sizes in pixels follow the screen's DPI
        self.geometry(f"{int(760 * scale)}x{int(620 * scale)}")
        self.minsize(int(480 * scale), int(360 * scale))
        self.configure(bg=BG)
        icon = os.path.join(BASE_DIR, "assets", "icon.ico")
        if os.path.isfile(icon):
            self.iconbitmap(icon)
        self.cfg = load_config()
        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure("TCombobox", fieldbackground=FIELD, background=FIELD, foreground=FG,
                        arrowcolor=FG, bordercolor=FIELD, lightcolor=FIELD, darkcolor=FIELD)
        style.map("TCombobox", fieldbackground=[("readonly", FIELD)], foreground=[("readonly", FG)],
                  selectbackground=[("readonly", FIELD)], selectforeground=[("readonly", FG)])
        self.option_add("*TCombobox*Listbox.background", FIELD)
        self.option_add("*TCombobox*Listbox.foreground", FG)
        self.option_add("*TCombobox*Listbox.selectBackground", ACCENT)
        style.configure("Horizontal.TProgressbar", background=ACCENT, troughcolor=FIELD,
                        bordercolor=BG, lightcolor=ACCENT, darkcolor=ACCENT)
        style.configure("Vertical.TScrollbar", background="#33333b", troughcolor=FIELD, bordercolor=FIELD,
                        lightcolor="#33333b", darkcolor="#33333b", arrowcolor=MUTED, gripcount=0)
        style.map("Vertical.TScrollbar", background=[("active", "#44444d")])

        top = tk.Frame(self, bg=BG)
        top.pack(fill="x", padx=16, pady=(16, 8))
        self.url = tk.Entry(top, bg=FIELD, fg=FG, insertbackground=FG, relief="flat", font=FONT)
        self.url.pack(side="left", fill="x", expand=True, ipady=7, padx=(0, 8))
        self.url.bind("<Return>", lambda e: self.run())
        self.btn = flat_button(top, "Resumir", self.run, primary=True)
        self.btn.pack(side="left", ipady=4)

        # Pack the bottom bar before the text box so the text box can never push it out of view.
        bottom = tk.Frame(self, bg=BG)
        bottom.pack(side="bottom", fill="x", padx=16, pady=(6, 12))
        self.out = tk.Text(self, bg=FIELD, fg=FG, relief="flat", wrap="word", font=FONT, height=1,
                           padx=14, pady=12, spacing1=2, spacing3=4, insertbackground=FG)
        self.out.pack(fill="both", expand=True, padx=16)
        self.status = tk.Label(bottom, text="Pega un enlace de YouTube y pulsa Intro.",
                               bg=BG, fg=MUTED, font=SMALL, anchor="w")
        self.status.pack(side="left", fill="x", expand=True)
        for text, cmd in (("Acerca de", lambda: AboutDialog(self)), ("Ajustes", lambda: SettingsDialog(self)),
                          ("Historial", lambda: HistoryDialog(self)), ("Copiar", self.copy)):
            flat_button(bottom, text, cmd).pack(side="right")
        self.bar = ttk.Progressbar(bottom, mode="indeterminate", length=90)
        self.shown_key = None  # video shown from history; pressing Resumir again redoes it

        try:  # paste a link from the clipboard on start
            clip = self.clipboard_get()
            if "youtu" in clip:
                self.url.insert(0, clip.strip())
        except tk.TclError:
            pass
        self.url.focus_set()

    def set_status(self, msg):
        self.after(0, lambda: self.status.config(text=msg))

    def copy(self):
        self.clipboard_clear()
        self.clipboard_append(self.out.get("1.0", "end").strip())
        self.set_status("Copiado.")

    def backend(self):
        """Return a summarize(content) callable for the configured connection, or an error message."""
        cli_model, api_model = MODELS[self.cfg["model"]]
        if self.cfg["backend"] == "api":
            key = self.cfg["api_key"]
            if not key:
                return None, "Falta la clave de la API. Ábrela en Ajustes."
            return (lambda c: summarize_api(c, key, api_model)), None
        claude = find_claude(self.cfg["claude_path"])
        if not claude:
            return None, "No encuentro Claude Code. Conéctalo en Ajustes."
        return (lambda c: summarize_cli(c, claude, cli_model)), None

    def show_text(self, text):
        self.out.delete("1.0", "end")
        self.out.insert("1.0", text)
        self.out.see("1.0")

    def show_entry(self, it, msg=None):
        self.url.delete(0, "end")
        self.url.insert(0, it["url"])
        self.show_text(f"{it['title']}\n{it['channel']} · {it['duration']}\n\n{it['summary']}")
        self.shown_key = it["key"]
        self.status.config(text=msg or f"Del historial ({it['date']}) · 0 tokens")

    def run(self):
        link = self.url.get().strip()
        if not link or str(self.btn["state"]) == "disabled":
            return
        key = video_key(link)
        cached = next((it for it in load_history() if it["key"] == key), None)
        if cached and self.shown_key != key:  # already summarized: free, unless asked again
            self.show_entry(cached, f"Ya lo tenías en el historial · 0 tokens · "
                                    f"pulsa Resumir otra vez para rehacerlo")
            return
        summarize, err = self.backend()
        if err:
            self.set_status(err)
            SettingsDialog(self)
            return
        self.btn.config(state="disabled")
        self.out.delete("1.0", "end")
        self.bar.pack(side="right", padx=8)
        self.bar.start(12)
        threading.Thread(target=self.work, args=(link, key, summarize), daemon=True).start()

    def work(self, link, key, summarize):
        t0 = time.time()
        entry = None
        try:
            info, text = get_transcript(link, self.set_status)
            self.set_status("Resumiendo…")
            summary, tokens = summarize(build_input(info, text))
            saved = FULL_SESSION_OVERHEAD - LEAN_OVERHEAD[self.cfg["backend"]]
            entry = {"key": key, "url": link, "title": info.get("title") or "",
                     "channel": info.get("channel") or info.get("uploader") or "",
                     "duration": info.get("duration_string") or "",
                     "date": time.strftime("%d/%m/%Y %H:%M"), "model": self.cfg["model"],
                     "tokens": tokens, "saved": saved, "summary": summary}
            msg = (f"Listo en {time.time() - t0:.0f} s · {fmt(tokens)} tokens · "
                   f"~{fmt(saved)} ahorrados (estimado)")
        except Exception as e:
            summary, msg = f"Error: {e}", "Ha fallado."
        self.after(0, self.done, entry, summary, msg)

    def done(self, entry, text, msg):
        if entry:
            items = [it for it in load_history() if it["key"] != entry["key"]]
            save_history([entry] + items)
            self.show_entry(entry, msg)
        else:
            self.show_text(text)
            self.status.config(text=msg)
        self.bar.stop()
        self.bar.pack_forget()
        self.btn.config(state="normal")


if __name__ == "__main__":
    App().mainloop()
