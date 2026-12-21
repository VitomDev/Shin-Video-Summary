"""Core logic: transcripts, prompts and Claude calls. No UI code here.

Status updates are reported as (key, kwargs) pairs; the UI translates them.
User-facing failures raise UserError with an i18n key.
"""
import glob
import json
import logging
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request

from . import APP_NAME, GITHUB_REPO, __version__

log = logging.getLogger("destil")
IS_WIN = sys.platform == "win32"
IS_MAC = sys.platform == "darwin"
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

MODELS = {  # key -> (Claude Code alias, API model id)
    "haiku": ("haiku", "claude-haiku-5-5"),
    "sonnet": ("sonnet", "claude-sonnet-5-5"),
    "opus": ("opus", "claude-opus-5-5"),
}
LENGTHS = ("short", "normal", "detailed")
LANGUAGE_NAMES = {"es": "Spanish", "en": "English", "fr": "French", "de": "German",
                  "it": "Italian", "pt": "Portuguese"}

# Token-savings estimate. A clean Claude Code session (built-in tools only, no MCP servers or
# plugins) loads about 37k tokens of context before doing anything; measured with a one-line
# prompt. Setups with connectors or plugins load far more (98k on the machine this was built on).
# Destil's lean CLI call loads about 1.4k, and the API call has no such overhead. The estimate
# is a floor: a regular session also spends tokens fetching and reading the video page.
CLEAN_SESSION_OVERHEAD = 37_000
LEAN_OVERHEAD = {"cli": 1_400, "api": 0}

CHUNK_CHARS = 350_000  # about 90k tokens: long transcripts are summarized in parts


def estimated_savings(backend):
    return CLEAN_SESSION_OVERHEAD - LEAN_OVERHEAD.get(backend, 0)


class Cancelled(Exception):
    pass


class UserError(Exception):
    """An error to show the user; key is an i18n string key."""

    def __init__(self, key, **kw):
        super().__init__(key)
        self.key, self.kw = key, kw


class CancelToken:
    def __init__(self):
        self.event = threading.Event()
        self.proc = None

    def cancel(self):
        self.event.set()
        proc = self.proc
        if proc and proc.poll() is None:
            proc.kill()

    def check(self):
        if self.event.is_set():
            raise Cancelled()


# ---------- links ----------

def video_key(link):
    """Stable key for a YouTube link (its video id), so the same video matches in any URL form."""
    m = re.search(r"(?:v=|youtu\.be/|shorts/|embed/|live/)([\w-]{11})", link)
    return m.group(1) if m else link.strip()


def is_playlist_only(link):
    return "list=" in link and video_key(link) == link.strip()


def parse_version(s):
    return tuple(int(x) for x in re.findall(r"\d+", s or "")[:3])


# ---------- transcript ----------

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


def json3_text(data):
    parts = ["".join(s.get("utf8", "") for s in ev.get("segs", [])) for ev in data.get("events", [])]
    return re.sub(r"\s+", " ", " ".join(parts)).strip()


def friendly_error(exc):
    msg = str(exc).lower()
    rules = [
        (("private video",), "err_private"),
        (("confirm your age", "age-restricted", "inappropriate for some users"), "err_age"),
        (("members-only", "join this channel", "members only"), "err_members"),
        (("premieres in", "live event will begin", "is_upcoming"), "err_upcoming"),
        (("unsupported url", "is not a valid url"), "err_url"),
        (("getaddrinfo", "timed out", "unable to download webpage", "urlopen error",
          "connection"), "err_network"),
        (("unavailable", "not available", "has been removed", "terminated", "does not exist"),
         "err_unavailable"),
    ]
    for needles, key in rules:
        if any(n in msg for n in needles):
            return UserError(key)
    log.error("yt-dlp error: %s", exc)
    return UserError("err_youtube")


def get_transcript(link, status, token, use_whisper=True):
    from yt_dlp import YoutubeDL
    from yt_dlp.utils import DownloadError

    if is_playlist_only(link):
        raise UserError("err_playlist")
    status("st_reading")
    opts = {"quiet": True, "no_warnings": True, "skip_download": True, "noplaylist": True}
    try:
        with YoutubeDL(opts) as ydl:
            info = ydl.extract_info(link, download=False)
            token.check()
            if info.get("_type") == "playlist":
                raise UserError("err_playlist")
            if info.get("live_status") == "is_upcoming":
                raise UserError("err_upcoming")
            if info.get("is_live") or info.get("live_status") == "is_live":
                raise UserError("err_live")
            track = pick_track(info)
            text = json3_text(json.loads(ydl.urlopen(track).read().decode("utf-8"))) if track else ""
    except DownloadError as e:
        raise friendly_error(e)
    token.check()
    if len(text) < 200:
        if not use_whisper:
            raise UserError("err_no_captions")
        text = whisper_text(link, status, token)
    return info, text


def whisper_text(link, status, token):
    from yt_dlp import YoutubeDL
    from yt_dlp.utils import DownloadError

    tmp = tempfile.mkdtemp(prefix="destil_")
    try:
        status("st_audio")

        def hook(_):
            token.check()

        opts = {"quiet": True, "no_warnings": True, "format": "bestaudio", "noplaylist": True,
                "outtmpl": os.path.join(tmp, "a.%(ext)s"), "progress_hooks": [hook]}
        try:
            with YoutubeDL(opts) as ydl:
                ydl.download([link])
        except DownloadError as e:
            raise friendly_error(e)
        audio = glob.glob(os.path.join(tmp, "a.*"))[0]
        return transcribe(audio, status, token)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def cuda_available():
    try:
        import ctranslate2
        return ctranslate2.get_cuda_device_count() > 0
    except Exception:
        return False


def transcribe(audio, status, token):
    from faster_whisper import WhisperModel

    def run(model):
        segments, info = model.transcribe(audio, vad_filter=True)
        out = []
        for seg in segments:
            token.check()
            out.append(seg.text.strip())
            status("st_transcribing", pct=min(99, int(100 * seg.end / max(info.duration, 1))))
        return " ".join(out)

    if cuda_available():
        try:
            status("st_whisper_gpu")
            return run(WhisperModel("large-v3-turbo", device="cuda", compute_type="float16"))
        except Cancelled:
            raise
        except Exception:
            log.warning("Whisper on GPU failed; falling back to CPU", exc_info=True)
    status("st_whisper_cpu")
    return run(WhisperModel("small", device="cpu", compute_type="int8"))


# ---------- prompts ----------

LENGTH_RULES = {
    "short": "Then 3 to 6 bullet points starting with '• ' with the key takeaways. No section titles.",
    "normal": ("Then sections with a short UPPERCASE title and bullet points starting with '• ', "
               "following the order of the video, with its concrete facts, examples and advice."),
    "detailed": ("Then sections with a short UPPERCASE title and bullet points starting with '• ', one "
                 "section per part of the video, in order. Be thorough: keep figures, names, steps, "
                 "examples and the reasoning behind each point."),
}


def output_language(summary_lang, ui_lang):
    """English name of the language to write in, or None for 'same as the video'."""
    if summary_lang == "video":
        return None
    return LANGUAGE_NAMES.get(ui_lang if summary_lang == "app" else summary_lang, "English")


def _language_rule(lang):
    return f"Write in {lang}." if lang else "Write in the same language as the transcript."


def summary_prompt(length, lang):
    return (
        "You summarize videos from their automatic transcript. The transcript may contain speech-"
        "recognition errors: fix them from context. " + _language_rule(lang) + " "
        "Use plain text, no markdown (no #, no **, no tables).\n"
        "Structure: first, one line with the main idea or answer of the video. "
        + LENGTH_RULES.get(length, LENGTH_RULES["normal"]) + " "
        "If the video contains advertising or self-promotion, end with one line that starts with "
        "the word 'Note' translated to the output language, saying where it is and what it promotes.\n"
        "Stay faithful to the content: add no opinions and no outside information."
    )


def partial_prompt(lang):
    return ("You take notes on one part of a long video transcript. " + _language_rule(lang) + " "
            "Write dense plain-text bullet points starting with '• ' with every fact, example, piece "
            "of advice and promotion in this part, in order. No introduction.")


def ask_prompt(lang):
    return ("You answer questions about a video using only its transcript. If the transcript does "
            "not contain the answer, say so plainly. " + _language_rule(lang) + " "
            "Plain text, no markdown. Be concise.")


def build_input(info, text, label="TRANSCRIPT"):
    return (f"Title: {info.get('title')}\nChannel: {info.get('channel') or info.get('uploader')}\n"
            f"Duration: {info.get('duration_string')}\n"
            f"Description: {(info.get('description') or '')[:800]}\n\n{label}:\n{text}")


# ---------- Claude ----------

def claude_candidates():
    home = os.path.expanduser("~")
    if IS_WIN:
        local, roaming = os.environ.get("LOCALAPPDATA", ""), os.environ.get("APPDATA", "")
        fixed = [os.path.join(home, ".local", "bin", "claude.exe"),
                 os.path.join(roaming, "npm", "claude.cmd")]
        # Last resort: the copy bundled with the Claude desktop app (location may change).
        bundled = glob.glob(os.path.join(local, "Claude-Data", "*", "claude-code", "*", "*", "claude.exe"))
        bundled += glob.glob(os.path.join(local, "AnthropicClaude", "**", "claude.exe"), recursive=True)
        bundled.sort(key=os.path.getmtime, reverse=True)
        return fixed + bundled
    return [os.path.join(home, ".local", "bin", "claude"), os.path.join(home, ".claude", "local", "claude"),
            "/opt/homebrew/bin/claude", "/usr/local/bin/claude", os.path.join(home, ".npm-global", "bin", "claude")]


def find_claude(custom=""):
    if custom and os.path.isfile(custom):
        return custom
    found = shutil.which("claude")
    if found:
        return found
    return next((c for c in claude_candidates() if os.path.isfile(c)), None)


def cli_auth(claude):
    """Claude Code's sign-in state as reported by `claude auth status`, or None if it cannot tell."""
    try:
        r = subprocess.run([claude, "auth", "status", "--json"], capture_output=True, timeout=30,
                           cwd=tempfile.gettempdir(), creationflags=NO_WINDOW)
        data = json.loads(r.stdout.decode("utf-8", "replace"))
    except (OSError, subprocess.SubprocessError, ValueError):
        log.exception("claude auth status failed")
        return None
    return data if isinstance(data, dict) and "loggedIn" in data else None


def cli_logged_in(claude):
    """True or False, or None when this Claude Code cannot report it (then just try the call)."""
    state = cli_auth(claude)
    return None if state is None else bool(state["loggedIn"])


class CliLogin:
    """Runs `claude auth login` with no window. Claude Code opens the browser itself; if it cannot,
    `url` gets the sign-in page and a code shown there can be passed to send_code()."""

    def __init__(self, claude):
        self.claude = claude
        self.url = None
        self.proc = None

    def start(self):
        self.proc = subprocess.Popen([self.claude, "auth", "login", "--claudeai"], stdin=subprocess.PIPE,
                                     stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                     cwd=tempfile.gettempdir(), creationflags=NO_WINDOW)
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self):
        for raw in self.proc.stdout:
            m = re.search(r"https://\S+", raw.decode("utf-8", "replace"))
            if m and not self.url:
                self.url = m.group(0).rstrip(".,)")

    def send_code(self, code):
        try:
            self.proc.stdin.write((code.strip() + "\n").encode("utf-8"))
            self.proc.stdin.flush()
        except (OSError, AttributeError):
            log.exception("Could not pass the sign-in code")

    def cancel(self):
        if self.proc and self.proc.poll() is None:
            self.proc.kill()

    def wait(self, token, timeout=900):
        """Block until signed in (True), the login ends or times out (False), or token is cancelled."""
        start = time.monotonic()
        try:
            while time.monotonic() - start < timeout:
                if token.event.wait(2):
                    raise Cancelled()
                if cli_logged_in(self.claude):
                    try:  # let it finish on its own once the credentials are saved
                        self.proc.wait(5)
                    except subprocess.TimeoutExpired:
                        pass
                    return True
                if self.proc.poll() is not None:
                    return bool(cli_logged_in(self.claude))
            return False
        finally:
            self.cancel()


def call_cli(system, content, claude, model, token):
    env = dict(os.environ, ENABLE_CLAUDEAI_MCP_SERVERS="false")
    cmd = [claude, "-p", "--model", model, "--tools", "", "--strict-mcp-config",
           "--setting-sources", "project", "--no-session-persistence",
           "--system-prompt", system, "--output-format", "json"]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            env=env, cwd=tempfile.gettempdir(), creationflags=NO_WINDOW)
    token.proc = proc
    out, err = proc.communicate(content.encode("utf-8"))
    token.proc = None
    token.check()
    out, err = out.decode("utf-8", "replace"), err.decode("utf-8", "replace")
    try:
        data = json.loads(out)
    except ValueError:
        detail = (err or out).strip()
        log.error("Claude Code failed (%s): %s", proc.returncode, detail[:2000])
        if "login" in detail.lower() or "auth" in detail.lower():
            raise UserError("err_cli_login")
        raise UserError("err_cli", detail=detail[:300] or str(proc.returncode))
    if data.get("is_error"):
        detail = data.get("result") or ""
        log.error("Claude Code error: %s", detail)
        if "login" in detail.lower() or "auth" in detail.lower():
            raise UserError("err_cli_login")
        raise UserError("err_cli", detail=detail[:300])
    u = data.get("usage", {})
    tokens = sum(u.get(k, 0) for k in ("input_tokens", "cache_creation_input_tokens",
                                       "cache_read_input_tokens", "output_tokens"))
    return (data.get("result") or "").strip(), tokens


def call_api(system, content, api_key, model, token, max_tokens=8000):
    body = json.dumps({"model": model, "max_tokens": max_tokens, "system": system,
                       "messages": [{"role": "user", "content": content}]}).encode("utf-8")
    req = urllib.request.Request("https://api.anthropic.com/v1/messages", data=body, headers={
        "x-api-key": api_key, "anthropic-version": "2023-06-01", "content-type": "application/json",
        "user-agent": f"{APP_NAME}/{__version__}"})
    try:
        with urllib.request.urlopen(req, timeout=600) as r:
            data = json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        try:
            detail = json.loads(e.read().decode("utf-8"))["error"]["message"]
        except Exception:
            detail = str(e)
        log.error("API error %s: %s", e.code, detail)
        if e.code in (401, 403):
            raise UserError("err_api_key")
        if e.code == 429:
            raise UserError("err_api_rate")
        raise UserError("err_api", detail=detail[:300])
    except (urllib.error.URLError, TimeoutError) as e:
        log.error("API network error: %s", e)
        raise UserError("err_network")
    token.check()
    text = "".join(b.get("text", "") for b in data.get("content", []) if b.get("type") == "text")
    u = data.get("usage", {})
    return text.strip(), u.get("input_tokens", 0) + u.get("output_tokens", 0)


def call_claude(system, content, cfg, token):
    cli_model, api_model = MODELS.get(cfg["model"], MODELS["haiku"])
    if cfg["backend"] == "api":
        if not cfg.get("api_key"):
            raise UserError("err_no_key")
        return call_api(system, content, cfg["api_key"], api_model, token)
    claude = find_claude(cfg.get("claude_path", ""))
    if not claude:
        raise UserError("err_no_claude")
    return call_cli(system, content, claude, cli_model, token)


def test_connection(cfg, token):
    text, _ = call_claude("Reply with exactly: OK", "ping", cfg, token)
    return text


def summarize(info, text, cfg, length, token, status):
    lang = output_language(cfg["summary_lang"], cfg["ui_lang"])
    system = summary_prompt(length, lang)
    if len(text) <= CHUNK_CHARS:
        status("st_summarizing")
        return call_claude(system, build_input(info, text), cfg, token)
    parts = [text[i:i + CHUNK_CHARS] for i in range(0, len(text), CHUNK_CHARS)]
    notes, total = [], 0
    for i, part in enumerate(parts, 1):
        status("st_part", i=i, n=len(parts))
        note, used = call_claude(partial_prompt(lang), build_input(info, part, f"TRANSCRIPT, PART {i} OF {len(parts)}"),
                                 cfg, token)
        notes.append(note)
        total += used
    status("st_combining")
    final, used = call_claude(system, build_input(info, "\n\n".join(notes), "NOTES FROM EACH PART OF THE VIDEO"),
                              cfg, token)
    return final, total + used


def ask(entry, question, cfg, token):
    lang = output_language(cfg["summary_lang"], cfg["ui_lang"])
    info = {"title": entry.get("title"), "channel": entry.get("channel"), "duration_string": entry.get("duration")}
    transcript = entry.get("transcript", "")[:3 * CHUNK_CHARS]
    content = build_input(info, transcript) + f"\n\nQUESTION:\n{question}"
    return call_claude(ask_prompt(lang), content, cfg, token)


# ---------- updates ----------

def check_update():
    """Return (version, url) of a newer release on GitHub, or None. Never raises."""
    try:
        req = urllib.request.Request(f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest",
                                     headers={"user-agent": f"{APP_NAME}/{__version__}",
                                              "accept": "application/vnd.github+json"})
        with urllib.request.urlopen(req, timeout=10) as r:
            data = json.loads(r.read().decode("utf-8"))
        latest = data.get("tag_name", "")
        if parse_version(latest) > parse_version(__version__):
            return latest.lstrip("v"), data.get("html_url")
    except Exception as e:
        log.info("Update check skipped: %s", e)
    return None
