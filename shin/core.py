"""Core logic: transcripts, prompts and AI calls. No UI code here.

Status updates are reported as (key, kwargs) pairs; the UI translates them.
User-facing failures raise UserError with an i18n key.
"""
import contextlib
import glob
import http.client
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
import weakref

from . import APP_NAME, GITHUB_REPO, __version__, storage

log = logging.getLogger("shin")
IS_WIN = sys.platform == "win32"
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
# Shin's lean CLI call loads about 0.35k (CLI_ENV turns off CLAUDE.md, memory, environment and git
# context), and the API call has no such overhead. The estimate
# is a floor: a regular session also spends tokens fetching and reading the video page.
CLEAN_SESSION_OVERHEAD = 37_000
LEAN_OVERHEAD = {"cli": 350, "api": 0}
# Claude Code adds the user's CLAUDE.md, memory, environment and git instructions to every call. They
# have nothing to do with a video, cost about 1.2k tokens, and can confuse the model.
CLI_ENV = {"ENABLE_CLAUDEAI_MCP_SERVERS": "false", "CLAUDE_CODE_DISABLE_CLAUDE_MDS": "1",
           "CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1", "CLAUDE_CODE_DISABLE_ENVIRONMENT_INFO": "1",
           "CLAUDE_CODE_DISABLE_GIT_INSTRUCTIONS": "1"}
TASK_SUMMARY = "Summarize this video."

CHUNK_CHARS = 350_000  # about 90k tokens: long transcripts are summarized in parts

# Visual mode: frames sent with the transcript. A 640x360 frame costs about 300 tokens.
FRAME_EVERY = 15  # aim for one frame per this many seconds of video...
MIN_FRAMES, MAX_FRAMES = 8, 60  # ...within these bounds
FRAME_WIDTH = 640
# Formats tried in order. YouTube refuses some (AV1 often answers 403), so H.264 goes first.
VIDEO_FORMATS = ("bv*[height<=360][vcodec^=avc1]", "bv*[height<=480][vcodec^=avc1]", "18",
                 "bv*[height<=480]", "wv*")
AUDIO_FORMATS = ("bestaudio", "bestaudio[acodec^=opus]", "bestaudio[ext=m4a]", "ba*")
JS_RUNTIMES = ("deno", "node", "bun")  # yt-dlp solves YouTube's JS challenges with one of these
SPARSE_WORDS_PER_MIN = 40  # below this a video has too little speech for a transcript-only summary
NEEDS_VISUAL = "[NEEDS_VISUAL]"


def estimated_savings(backend):
    """Tokens saved compared with a regular Claude Code session; only measured for Claude."""
    if backend not in LEAN_OVERHEAD:
        return 0
    return CLEAN_SESSION_OVERHEAD - LEAN_OVERHEAD[backend]


class Cancelled(Exception):
    pass


class UserError(Exception):
    """An error to show the user; key is an i18n string key. retry: seconds to wait before trying the
    same request again (0 = the usual pause), or None when trying again would not help."""

    def __init__(self, key, **kw):
        super().__init__(key)
        self.key, self.kw = key, kw
        self.retry = None


class Partial(str):
    """An answer cut short because the AI reached its output limit."""


_tokens = weakref.WeakSet()  # every job, so that closing the app can stop them all
_children = set()  # running programs that Shin started
_temps = set()  # temporary folders in use


def kill_tree(proc):
    """End a program Shin started and whatever it started itself: claude.cmd and codex.cmd run the real
    program as a child of cmd.exe, which would otherwise go on alone."""
    if IS_WIN:
        try:
            subprocess.run([os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "taskkill.exe"),
                            "/PID", str(proc.pid), "/T", "/F"], capture_output=True, timeout=10,
                           creationflags=NO_WINDOW)
        except (OSError, subprocess.SubprocessError):
            log.exception("taskkill failed")
    if proc.poll() is None:
        proc.kill()


class CancelToken:
    def __init__(self):
        self.event = threading.Event()
        self.proc = None
        _tokens.add(self)

    def cancel(self):
        self.event.set()
        proc = self.proc
        if proc and proc.poll() is None:
            kill_tree(proc)

    def check(self):
        if self.event.is_set():
            raise Cancelled()


def cancel_all():
    for token in list(_tokens):
        token.cancel()


def idle():
    """True when no program started by Shin is running and no temporary folder is in use."""
    return not _temps and all(p.poll() is not None for p in list(_children))


def force_stop():
    """Last resort when closing: end what did not stop by itself and delete its temporary folders."""
    for proc in list(_children):
        if proc.poll() is None:
            proc.kill()
    for folder in list(_temps):
        shutil.rmtree(folder, ignore_errors=True)


def run_child(cmd, data, token, **kw):
    """Run a program with `data` on its stdin: (exit code, stdout, stderr). Cancelling the token ends it."""
    token.check()
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            creationflags=NO_WINDOW, **kw)
    _children.add(proc)
    token.proc = proc
    try:
        if token.event.is_set():  # cancelled while it was starting
            token.cancel()
        out, err = proc.communicate(data)
    finally:
        token.proc = None
        _children.discard(proc)
    token.check()
    return proc.returncode, out.decode("utf-8", "replace"), err.decode("utf-8", "replace")


# ---------- temporary folders ----------

TEMP_PREFIX = "shin_"
TEMP_MARK = ".shin-video-summary"  # says that Shin made the folder: other programs may use the prefix too
TEMP_OLD = 24 * 3600


@contextlib.contextmanager
def temp_folder(prefix=TEMP_PREFIX):
    folder = tempfile.mkdtemp(prefix=prefix)
    _temps.add(folder)
    try:
        open(os.path.join(folder, TEMP_MARK), "wb").close()
        yield folder
    finally:
        shutil.rmtree(folder, ignore_errors=True)
        _temps.discard(folder)


def _is_link(folder):
    return os.path.islink(folder) or getattr(os.path, "isjunction", os.path.islink)(folder)


def clean_old_temps():
    """Delete the temporary folders that Shin left behind if it was ended by force. Only its own ones."""
    for folder in glob.glob(os.path.join(glob.escape(tempfile.gettempdir()), TEMP_PREFIX + "*")):
        try:
            if folder in _temps or _is_link(folder):
                continue
            if time.time() - os.path.getmtime(os.path.join(folder, TEMP_MARK)) > TEMP_OLD:
                shutil.rmtree(folder, ignore_errors=True)
        except OSError:
            pass  # no mark: not ours


# ---------- links ----------

def video_key(link):
    """Stable key for a YouTube link (its video id), so the same video matches in any URL form."""
    m = re.search(r"(?:v=|youtu\.be/|shorts/|embed/|live/)([\w-]{11})", link)
    return m.group(1) if m else link.strip()


def is_playlist_only(link):
    return "list=" in link and video_key(link) == link.strip()


def parse_version(s):
    return tuple(int(x) for x in re.findall(r"\d+", s or "")[:3])


# ---------- yt-dlp ----------

# YouTube changes often and breaks older yt-dlp versions. The installed app keeps yt-dlp (and the
# yt-dlp-ejs challenge solver that goes with it) up to date by itself: once a day it downloads the
# newest wheels from PyPI, checks their SHA-256, and puts them in front of the bundled copies on
# sys.path. Wheels are zip files that Python imports directly.
YTDLP_PACKAGES = {"yt-dlp": "yt_dlp", "yt-dlp-ejs": "yt_dlp_ejs"}
YTDLP_CHECK_EVERY = 24 * 3600


def ytdlp_dir():
    path = os.path.join(storage.cache_dir(), "yt-dlp")
    os.makedirs(path, exist_ok=True)
    return path


def _ytdlp_state():
    try:
        with open(os.path.join(ytdlp_dir(), "state.json"), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _save_ytdlp_state(state):
    path = os.path.join(ytdlp_dir(), "state.json")
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        json.dump(state, f)
    os.replace(path + ".tmp", path)


def bundled_version(dist):
    import importlib.metadata
    try:
        return importlib.metadata.version(dist)
    except importlib.metadata.PackageNotFoundError:
        return "0"


def activate_ytdlp():
    """Use the downloaded yt-dlp wheels when they are newer than the bundled ones. Call before yt_dlp
    is imported. Returns the yt-dlp version in use."""
    state = _ytdlp_state()
    in_use = bundled_version("yt-dlp")
    for dist, module in YTDLP_PACKAGES.items():
        got = state.get(dist) or {}
        path = os.path.join(ytdlp_dir(), got.get("file", ""))
        if not got.get("file") or not os.path.isfile(path):
            continue
        if parse_version(got.get("version")) <= parse_version(bundled_version(dist)):
            continue
        if module in sys.modules:
            log.info("%s already imported; %s %s is used from the next start", module, dist, got["version"])
            continue
        if path not in sys.path:
            sys.path.insert(0, path)
        if dist == "yt-dlp":
            in_use = got["version"]
    return in_use


def _pypi_wheel(dist):
    req = urllib.request.Request(f"https://pypi.org/pypi/{dist}/json",
                                 headers={"user-agent": f"{APP_NAME}/{__version__}"})
    with urllib.request.urlopen(req, timeout=15) as r:
        data = json.loads(r.read().decode("utf-8"))
    version = data["info"]["version"]
    wheel = next((u for u in data["urls"] if u.get("packagetype") == "bdist_wheel"
                  and u["filename"].endswith("-py3-none-any.whl")), None)
    return version, wheel


def _download_checked(url, path, sha256):
    import hashlib
    req = urllib.request.Request(url, headers={"user-agent": f"{APP_NAME}/{__version__}"})
    with urllib.request.urlopen(req, timeout=60) as r:
        data = r.read()
    if hashlib.sha256(data).hexdigest() != sha256:
        raise ValueError(f"checksum mismatch for {url}")
    with open(path + ".tmp", "wb") as f:
        f.write(data)
    os.replace(path + ".tmp", path)


def update_ytdlp(force=False):
    """Download newer yt-dlp and yt-dlp-ejs wheels, at most once a day. Never raises.
    Returns the new yt-dlp version when one was downloaded, else None."""
    state = _ytdlp_state()
    if not force and time.time() - state.get("checked", 0) < YTDLP_CHECK_EVERY:
        return None
    new = None
    try:
        for dist in YTDLP_PACKAGES:
            version, wheel = _pypi_wheel(dist)
            have = (state.get(dist) or {}).get("version") or "0"
            if parse_version(version) <= max(parse_version(have), parse_version(bundled_version(dist))):
                continue
            if not wheel or not wheel.get("digests", {}).get("sha256"):
                continue
            _download_checked(wheel["url"], os.path.join(ytdlp_dir(), wheel["filename"]), wheel["digests"]["sha256"])
            old = (state.get(dist) or {}).get("file")
            state[dist] = {"version": version, "file": wheel["filename"]}
            if old and old != wheel["filename"]:
                try:
                    os.remove(os.path.join(ytdlp_dir(), old))
                except OSError:
                    pass  # still in use by this run; cleaned up next time
            log.info("Downloaded %s %s", dist, version)
            if dist == "yt-dlp":
                new = version
        state["checked"] = time.time()
        _save_ytdlp_state(state)
    except Exception as e:
        log.info("yt-dlp update skipped: %s", e)
    return new

def bundled_deno():
    """The Deno shipped with the app (bin/ in the PyInstaller bundle), or the one the `deno`
    package installs when running from source. None if there is neither."""
    exe = "deno.exe" if IS_WIN else "deno"
    base = getattr(sys, "_MEIPASS", None)
    if base:
        path = os.path.join(base, "bin", exe)
        return path if os.path.isfile(path) else None
    try:
        import deno
        return deno.find_deno_bin()
    except (ImportError, FileNotFoundError, OSError):
        return None


def js_runtimes():
    """JavaScript runtimes for yt-dlp's js_runtimes option: the bundled Deno first, then any found on
    this computer. Without one, YouTube refuses many downloads (HTTP 403) because yt-dlp cannot solve
    its challenges."""
    found = {}
    deno = bundled_deno()
    if deno:
        found["deno"] = {"path": deno}
    for name in JS_RUNTIMES:
        if name in found:
            continue
        path = shutil.which(name)
        if path:
            found[name] = {"path": path}
    return found


_ytdlp_logged = False


def ydl_opts(**extra):
    global _ytdlp_logged
    if not _ytdlp_logged:
        import yt_dlp.version
        log.info("Using yt-dlp %s from %s", yt_dlp.version.__version__, os.path.dirname(yt_dlp.version.__file__))
        _ytdlp_logged = True
    opts = {"quiet": True, "no_warnings": True, "noprogress": True, "noplaylist": True}
    runtimes = js_runtimes()
    if runtimes:
        opts["js_runtimes"] = runtimes
    opts.update(extra)
    return opts


def download_media(link, folder, name, formats, token, on_progress=None):
    """Download the first of `formats` that YouTube serves; return the file path. Formats that
    YouTube refuses (HTTP 403) or that the video lacks are skipped."""
    from yt_dlp import YoutubeDL
    from yt_dlp.utils import DownloadError

    def hook(d):
        token.check()
        total = d.get("total_bytes") or d.get("total_bytes_estimate")
        if on_progress and d.get("status") == "downloading" and total:
            on_progress(min(99, int(100 * d.get("downloaded_bytes", 0) / total)))

    error = None
    for fmt in formats:
        opts = ydl_opts(format=fmt, outtmpl=os.path.join(folder, name + ".%(ext)s"), progress_hooks=[hook])
        try:
            with YoutubeDL(opts) as ydl:
                ydl.download([link])
            files = [f for f in glob.glob(os.path.join(folder, name + ".*")) if not f.endswith(".part")]
            if files:
                return files[0]
        except DownloadError as e:
            token.check()
            msg = str(e).lower()
            if "403" not in msg and "format is not available" not in msg:
                raise friendly_error(e)
            log.info("Format %s refused, trying the next one: %s", fmt, e)
            error = e
        for f in glob.glob(os.path.join(folder, name + ".*")):  # leftovers of a refused format
            try:
                os.remove(f)
            except OSError:
                pass
    raise friendly_error(error or DownloadError("no format available"))


# ---------- transcript ----------

def pick_track(info):
    """The video's own language comes first: human captions, then automatic ones. Only without either,
    captions in another language, which are translations."""
    human = {k: v for k, v in (info.get("subtitles") or {}).items() if k != "live_chat"}
    auto = info.get("automatic_captions") or {}
    orig = [k for k in auto if k.endswith("-orig")]
    lang = (info.get("language") or (orig[0] if orig else "")).split("-")[0]

    def same(pool):
        return [k for k in pool if lang and k.split("-")[0] == lang]

    for pool, keys in ((human, same(human)), (auto, orig + same(auto)), (human, list(human)), (auto, list(auto)[:1])):
        for k in keys:
            fmt = next((f for f in pool[k] if f.get("ext") == "json3"), None)
            if fmt:
                return fmt["url"]
    return None


def json3_text(data):
    parts = ["".join(s.get("utf8", "") for s in ev.get("segs", [])) for ev in data.get("events", [])]
    return re.sub(r"\s+", " ", " ".join(parts)).strip()


def json3_segments(data):
    """[(start seconds, text)] of a json3 caption track, empty lines left out."""
    out = []
    for ev in data.get("events", []):
        text = re.sub(r"\s+", " ", "".join(s.get("utf8", "") for s in ev.get("segs", []))).strip()
        if text:
            out.append((ev.get("tStartMs", 0) / 1000, text))
    return out


def speech_is_sparse(text, duration):
    """True when a video says too little for a transcript-only summary (music, silent demos...)."""
    words = len((text or "").split())
    if not duration:
        return words == 0
    return words / max(duration / 60, 0.5) < SPARSE_WORDS_PER_MIN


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


def get_transcript(link, status, token, use_whisper=True, need_speech=True):
    """Return (info, text, segments). segments are [(start seconds, text)], possibly empty.
    With need_speech=False (visual mode) a video without captions or Whisper gives empty text."""
    from yt_dlp import YoutubeDL
    from yt_dlp.utils import DownloadError, YoutubeDLError

    if is_playlist_only(link):
        raise UserError("err_playlist")
    status("st_reading")
    opts = ydl_opts(skip_download=True)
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
            text, segments, failed = "", [], False
            try:
                if track:
                    data = json.loads(ydl.urlopen(track).read().decode("utf-8"))
                    text, segments = json3_text(data), json3_segments(data)
            except (YoutubeDLError, OSError, http.client.HTTPException, ValueError, AttributeError, TypeError) as e:
                log.warning("Could not download the captions: %s", e)  # often HTTP 429, or a page instead of JSON
                text, segments, failed = "", [], True
    except DownloadError as e:
        raise friendly_error(e)
    token.check()
    if failed and not use_whisper:
        raise UserError("err_captions")
    if len(text) < 200:
        if use_whisper:
            text, segments = whisper_text(link, status, token)
        elif need_speech:
            raise UserError("err_no_captions")
    return info, text, segments


def whisper_text(link, status, token):
    with temp_folder() as tmp:
        status("st_audio")
        audio = download_media(link, tmp, "a", AUDIO_FORMATS, token)
        return transcribe(audio, status, token)


# CUDA libraries Whisper needs on the GPU (CTranslate2 4.x: CUDA 12 and cuDNN 9). A GPU without
# them makes Whisper fail late, after downloading the large model, and a retry can hang.
CUDA_LIBS = ("cublas64_12.dll", "cudnn64_9.dll") if IS_WIN else ()
_gpu_failed = False  # set once Whisper fails on the GPU: the rest of the session uses the CPU


def _can_load(name):
    import ctypes

    for kw in ({}, {"winmode": 0}):  # the DLL directories CTranslate2 added, then PATH
        try:
            ctypes.WinDLL(name, **kw)
            return True
        except OSError:
            pass
    return False


def cuda_available():
    if _gpu_failed:
        return False
    try:
        import ctranslate2
        if ctranslate2.get_cuda_device_count() == 0:
            return False
    except Exception:
        return False
    missing = [lib for lib in CUDA_LIBS if not _can_load(lib)]
    if missing:
        log.info("GPU found but %s missing: Whisper runs on the CPU", ", ".join(missing))
        return False
    return True


def transcribe(audio, status, token):
    """Return (text, segments) of an audio file."""
    global _gpu_failed
    from faster_whisper import WhisperModel

    def run(model):
        segments, info = model.transcribe(audio, vad_filter=True)
        out = []
        for seg in segments:
            token.check()
            if seg.text.strip():
                out.append((seg.start, seg.text.strip()))
            status("st_transcribing", pct=min(99, int(100 * seg.end / max(info.duration, 1))))
        return " ".join(text for _, text in out), out

    if cuda_available():
        try:
            status("st_whisper_gpu")
            return run(WhisperModel("large-v3-turbo", device="cuda", compute_type="float16"))
        except Cancelled:
            raise
        except Exception:
            _gpu_failed = True
            log.warning("Whisper on GPU failed; falling back to CPU", exc_info=True)
    status("st_whisper_cpu")
    return run(WhisperModel("small", device="cpu", compute_type="int8"))


# ---------- frames (visual mode) ----------

def frame_budget(duration):
    return max(MIN_FRAMES, min(MAX_FRAMES, int((duration or 0) // FRAME_EVERY) + 1))


def get_frames(link, duration, status, token):
    """Download the video at low quality and return [(seconds, jpeg bytes)]. The file is deleted."""
    with temp_folder() as tmp:
        path = download_video(link, tmp, status, token)
        return extract_frames(path, frame_budget(duration), duration, status, token)


def download_video(link, folder, status, token):
    status("st_video", pct=0)
    return download_media(link, folder, "v", VIDEO_FORMATS, token,
                          on_progress=lambda pct: status("st_video", pct=pct))


def pick_frame_times(keys, budget, duration):
    """Choose up to `budget` keyframe times: the timeline is split into equal windows and each
    window keeps its biggest scene change, so frames cover the whole video and land on new shots.
    keys: [(seconds, signature)] where a signature is a tiny grayscale thumbnail (numpy array)."""
    import numpy as np

    keys = sorted(keys, key=lambda k: k[0])
    if len(keys) <= budget:
        return [t for t, _ in keys]
    change = [float("inf")] + [float(np.abs(b - a).mean()) for (_, a), (_, b) in zip(keys, keys[1:])]
    end = max(duration or 0, keys[-1][0] + 1e-6)
    best = {}
    for (t, _), c in zip(keys, change):
        w = min(budget - 1, int(t / end * budget))
        if w not in best or c > best[w][1]:
            best[w] = (t, c)
    return sorted(t for t, _ in best.values())


def _jpeg(frame, width=FRAME_WIDTH):
    from fractions import Fraction

    import av

    width = min(width, frame.width) // 2 * 2
    height = max(2, round(frame.height * width / frame.width / 2) * 2)
    img = frame.reformat(width=width, height=height, format="yuvj420p")
    cc = av.CodecContext.create("mjpeg", "w")
    cc.width, cc.height, cc.pix_fmt, cc.time_base = width, height, "yuvj420p", Fraction(1, 25)
    return b"".join(bytes(p) for p in cc.encode(img) + cc.encode(None))


def _keyframes(path):
    import av

    container = av.open(path)
    stream = container.streams.video[0]
    stream.codec_context.skip_frame = "NONKEY"  # decoding only keyframes is fast
    return container, container.decode(stream)


def extract_frames(path, budget, duration, status, token):
    import numpy as np

    status("st_frames", pct=0)
    keys = []
    container, frames = _keyframes(path)
    with container:
        for f in frames:
            token.check()
            t = float(f.time or 0)
            keys.append((t, f.reformat(width=32, height=18, format="gray").to_ndarray().astype(np.float32)))
            if duration:
                status("st_frames", pct=min(99, int(100 * t / duration)))
    wanted = {round(t, 3) for t in pick_frame_times(keys, budget, duration)}
    out = []
    container, frames = _keyframes(path)
    with container:
        for f in frames:
            token.check()
            t = float(f.time or 0)
            if round(t, 3) in wanted:
                wanted.discard(round(t, 3))
                out.append((t, _jpeg(f)))
    return sorted(out, key=lambda x: x[0])


def fmt_time(seconds):
    s = int(seconds or 0)
    return f"{s // 3600}:{s // 60 % 60:02d}:{s % 60:02d}" if s >= 3600 else f"{s // 60}:{s % 60:02d}"


def timed_lines(segments, every=20):
    """Group caption segments into lines of about `every` seconds, each starting with [m:ss]."""
    lines, start, buf = [], None, []
    for t, text in segments:
        if start is None:
            start = t
        elif t - start >= every:
            lines.append((start, f"[{fmt_time(start)}] " + " ".join(buf)))
            start, buf = t, []
        buf.append(text)
    if buf:
        lines.append((start, f"[{fmt_time(start)}] " + " ".join(buf)))
    return lines


def visual_blocks(text, segments, frames):
    """Content blocks for a visual summary: transcript lines and frames, in time order."""
    import base64

    blocks = []

    def add_text(s):
        if blocks and blocks[-1]["type"] == "text":
            blocks[-1]["text"] += "\n" + s
        else:
            blocks.append({"type": "text", "text": s})

    def add_frame(t, jpeg):
        add_text(f"[Frame at {fmt_time(t)}]")
        blocks.append({"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                                   "data": base64.b64encode(jpeg).decode("ascii")}})

    if segments:
        add_text("TRANSCRIPT WITH FRAMES, IN TIME ORDER:")
        items = [(t, 0, line) for t, line in timed_lines(segments)] + [(t, 1, j) for t, j in frames]
        for t, kind, value in sorted(items, key=lambda x: (x[0], x[1])):
            add_frame(t, value) if kind else add_text(value)
    else:
        add_text("TRANSCRIPT:\n" + (text.strip() or "(none: the video has no speech or captions)"))
        add_text("FRAMES, IN TIME ORDER:")
        for t, jpeg in frames:
            add_frame(t, jpeg)
    return blocks


def split_blocks(blocks, limit=CHUNK_CHARS):
    """Split content blocks into parts of at most `limit` characters of text each."""
    parts, cur, size = [], [], 0
    for b in blocks:
        n = len(b.get("text", ""))
        if cur and size + n > limit:
            parts.append(cur)
            cur, size = [], 0
        if n > limit:  # one huge text block: cut it
            for i in range(0, n, limit):
                parts.append([{"type": "text", "text": b["text"][i:i + limit]}])
            continue
        cur.append(b)
        size += n
    if cur:
        parts.append(cur)
    return parts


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


VISUAL_INTRO = (
    "You summarize videos from their transcript and from frames taken from the video, each labelled "
    "with its time. Use the frames for what is shown and not said: on-screen text, slides, code, "
    "diagrams, demonstrations, actions, places. Combine both into one summary; do not describe the "
    "frames one by one. The transcript may contain speech-recognition errors: fix them from context. "
    "It may be missing if the video has no speech: then summarize from the frames. ")
NEEDS_VISUAL_RULE = (
    "\nIf the transcript is empty, mostly music or noise, or too unclear to tell what the video is "
    "about or what happens in it (for example, it clearly depends on what is shown on screen), make "
    "the very first line exactly " + NEEDS_VISUAL + " and then write the best summary you can.")


def summary_prompt(length, lang, visual=False):
    intro = VISUAL_INTRO if visual else (
        "You summarize videos from their automatic transcript. The transcript may contain speech-"
        "recognition errors: fix them from context. ")
    return (
        intro + _language_rule(lang) + " "
        "Use plain text, no markdown (no #, no **, no tables).\n"
        "Structure: first, one line with the main idea or answer of the video. "
        + LENGTH_RULES.get(length, LENGTH_RULES["normal"]) + " "
        "If the video contains advertising or self-promotion, end with one line that starts with "
        "the word 'Note' translated to the output language, saying where it is and what it promotes.\n"
        "Stay faithful to the content: add no opinions and no outside information."
        + ("" if visual else NEEDS_VISUAL_RULE)
    )


def split_visual_hint(summary):
    """Strip the model's NEEDS_VISUAL marker: (clean summary, whether it asked for visual mode)."""
    text = (summary or "").lstrip()
    if text.startswith(NEEDS_VISUAL):
        return type(summary)(text[len(NEEDS_VISUAL):].lstrip()), True  # still Partial if it was
    return summary, False


def partial_prompt(lang, visual=False):
    source = ("transcript and frames (use the frames for what is shown and not said)" if visual
              else "transcript")
    return (f"You take notes on one part of a long video, from its {source}. " + _language_rule(lang) + " "
            "Write dense plain-text bullet points starting with '• ' with every fact, example, piece "
            "of advice and promotion in this part, in order. No introduction.")


def ask_prompt(lang, source="transcript"):
    return (f"You answer questions about a video using only its {source}. If the {source} does "
            "not contain the answer, say so plainly. " + _language_rule(lang) + " "
            "Plain text, no markdown. Be concise.")


def video_header(info):
    return (f"Title: {info.get('title')}\nChannel: {info.get('channel') or info.get('uploader')}\n"
            f"Duration: {info.get('duration_string')}\n"
            f"Description: {(info.get('description') or '')[:800]}")


def build_input(info, text, label="TRANSCRIPT"):
    return f"{video_header(info)}\n\n{label}:\n{text}"


# ---------- requests and answers ----------

# Pauses before each new attempt when a server is busy or the connection drops. A server that asks for a
# longer pause than MAX_RETRY_WAIT is not waited for: the user is told instead.
RETRY_WAITS = (2, 5, 12)
MAX_RETRY_WAIT = 60
# Why an answer ended (stop_reason, finish_reason): cut at a limit, or refused.
CUT_SHORT = ("max_tokens", "model_context_window_exceeded", "length", "model_length",
             "insufficient_system_resource", "error")
REFUSED = ("refusal", "content_filter")


def finish_answer(text, reason, name):
    """The answer to use, Partial if it is incomplete. An empty or refused answer is an error."""
    text = storage.whole_text(text or "").strip()
    if reason in REFUSED:
        log.error("%s refused to answer (%s)", name, reason)
        raise UserError("err_ai_refused", name=name)
    if not text:
        log.error("%s sent an empty answer (%s)", name, reason)
        raise UserError("err_ai_cut" if reason in CUT_SHORT else "err_ai_empty", name=name)
    if reason in CUT_SHORT:
        log.warning("%s sent an incomplete answer (%s)", name, reason)
        return Partial(text)
    return text


def with_retries(call, token):
    for wait in RETRY_WAITS + (None,):
        try:
            return call()
        except UserError as e:
            if e.retry is None or wait is None or e.retry > MAX_RETRY_WAIT:
                raise
            pause = e.retry or wait
            log.info("Trying again in %.0f s", pause)
        if token.event.wait(pause):
            raise Cancelled()


def _retry_after(headers):
    """Seconds the server asks to wait (a number or a date), or 0 if it does not say."""
    value = (headers.get("retry-after") or "").strip()
    try:
        return max(0.0, float(value))
    except ValueError:
        pass
    try:
        from email.utils import parsedate_to_datetime
        return max(0.0, parsedate_to_datetime(value).timestamp() - time.time())
    except (TypeError, ValueError, OverflowError):
        return 0


def _request_json(req, name, timeout, status_error, network_error="err_network", network_kw=None):
    """Send a request and return the JSON answer. status_error(code, detail) is the UserError for an HTTP
    error. Errors that may go away have `retry` set, for with_retries()."""
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        detail, code = _error_detail(e)
        log.error("%s error %s: %s", name, e.code, detail)
        error = status_error(e.code, detail[:300])
        again = (e.code in (408, 409, 429) or e.code >= 500) and code not in NO_CREDIT
        if again and (e.headers or {}).get("x-should-retry") != "false":
            error.retry = _retry_after(e.headers or {})
        raise error
    except (OSError, http.client.HTTPException) as e:  # URLError, RemoteDisconnected, IncompleteRead...
        reason = getattr(e, "reason", e)
        log.error("%s network error: %s: %s", name, type(reason).__name__, storage.redact(reason))
        error = UserError(network_error, **(network_kw or {}))
        # Nobody listens there, or it took the whole timeout: more of the same would not help.
        if not isinstance(reason, (ConnectionRefusedError, TimeoutError, http.client.InvalidURL)):
            error.retry = 0
        raise error
    except ValueError:
        log.error("%s sent something that is not JSON", name)
        raise UserError("err_ai_json", name=name)


NO_CREDIT = ("enforced_spend_limit_reached", "insufficient_quota")  # 429s that waiting does not solve


def _checked_key(key, name):
    """A key that can go in a header. Python would put a bad one in its own error message."""
    key = storage.clean_key(key)
    if not storage.key_is_valid(key):
        raise UserError("err_key_chars", name=name)
    storage.hide_secret(key)
    return key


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
            "/usr/local/bin/claude", os.path.join(home, ".npm-global", "bin", "claude")]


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
        _children.add(self.proc)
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
            self.proc.kill()  # not its children: one of them may be the user's browser
        _children.discard(self.proc)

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


def parse_cli_output(out):
    """The result object of `claude -p`: one JSON object, or the "result" line of stream-json."""
    try:
        data = json.loads(out)
        if isinstance(data, dict):
            return data
    except ValueError:
        pass
    for line in reversed(out.splitlines()):
        try:
            data = json.loads(line)
        except ValueError:
            continue
        if isinstance(data, dict) and data.get("type") == "result":
            return data
    raise ValueError("no result in Claude Code output")


# Claude Code reports the output limit as an API error, with this text and stop_reason "stop_sequence".
CLI_LIMIT = re.compile(r"output token maximum|context window limit", re.I)


def streamed_text(out):
    """What Claude wrote before an error. Only stream-json has it: with one JSON object it is lost.
    Claude Code asks for the rest a few times, so the pieces follow one another."""
    text = ""
    for line in out.splitlines():
        try:
            data = json.loads(line)
        except ValueError:
            continue
        message = data.get("message") if isinstance(data, dict) and data.get("type") == "assistant" else None
        if message and message.get("model") != "<synthetic>":  # that one is Claude Code's own error text
            text += "".join(b.get("text", "") for b in message.get("content") or [] if b.get("type") == "text")
    return text


def call_cli(system, content, claude, model, token):
    """content is text, or a list of content blocks (text and images), sent as stream-json."""
    env = dict(os.environ, **CLI_ENV)
    cmd = [claude, "-p", "--model", model, "--tools", "", "--strict-mcp-config",
           "--setting-sources", "project", "--no-session-persistence"]
    if isinstance(content, list):
        cmd += ["--input-format", "stream-json", "--output-format", "stream-json", "--verbose"]
        payload = json.dumps({"type": "user", "message": {"role": "user", "content": content}}) + "\n"
    else:
        cmd += ["--output-format", "json"]
        payload = content
    # The instructions go in a file: npm's claude.cmd runs through cmd.exe, which cuts an argument at its
    # first line break. The path is relative to the working folder, so it has nothing cmd.exe could misread.
    with temp_folder() as tmp:
        with open(os.path.join(tmp, "system.txt"), "w", encoding="utf-8", newline="\n") as f:
            f.write(system)
        cmd += ["--system-prompt-file", os.path.join(os.path.basename(tmp), "system.txt")]
        code, out, err = run_child(cmd, payload.encode("utf-8"), token, env=env, cwd=os.path.dirname(tmp))
    try:
        data = parse_cli_output(out)
    except ValueError:
        detail = storage.redact((err or out).strip())
        log.error("Claude Code failed (%s): %s", code, detail[:2000])
        if "login" in detail.lower() or "auth" in detail.lower():
            raise UserError("err_cli_login")
        raise UserError("err_cli", detail=detail[:300] or str(code))
    text, reason = data.get("result"), data.get("stop_reason")
    if data.get("is_error") and reason not in REFUSED:  # a refusal comes as an error too
        detail = storage.redact(text or "; ".join(map(str, data.get("errors") or [])))
        log.error("Claude Code error: %s", detail)
        if CLI_LIMIT.search(detail):
            text, reason = streamed_text(out), "max_tokens"
        elif "login" in detail.lower() or "auth" in detail.lower():
            raise UserError("err_cli_login")
        else:
            raise UserError("err_cli", detail=detail[:300])
    u = data.get("usage", {})
    tokens = sum(u.get(k, 0) for k in ("input_tokens", "cache_creation_input_tokens",
                                       "cache_read_input_tokens", "output_tokens"))
    return finish_answer(text, reason, "Claude"), tokens


# Current Claude models think before they answer and that counts as output too: with a low limit the
# thinking can leave no room for a detailed summary. Only what is used is billed. Above some 20k, Anthropic
# asks for streaming instead.
MAX_TOKENS = 16_000


def call_api(system, content, api_key, model, token, max_tokens=MAX_TOKENS):
    api_key = _checked_key(api_key, "Anthropic")
    body = json.dumps({"model": model, "max_tokens": max_tokens, "system": system,
                       "messages": [{"role": "user", "content": content}]}).encode("utf-8")
    req = urllib.request.Request("https://api.anthropic.com/v1/messages", data=body, headers={
        "x-api-key": api_key, "anthropic-version": "2023-06-01", "content-type": "application/json",
        "user-agent": f"{APP_NAME}/{__version__}"})

    def status_error(code, detail):
        if code in (401, 403):
            return UserError("err_api_key")
        return UserError("err_api_rate") if code == 429 else UserError("err_api", detail=detail)

    data = _request_json(req, "Anthropic", 600, status_error)
    token.check()
    if not isinstance(data, dict):
        raise UserError("err_ai_json", name="Anthropic")
    text = "".join(b.get("text", "") for b in data.get("content") or [] if b.get("type") == "text")
    u = data.get("usage") or {}
    return finish_answer(text, data.get("stop_reason"), "Claude"), u.get("input_tokens", 0) + u.get("output_tokens", 0)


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


# ---------- other AI providers ----------
# ChatGPT accounts go through Codex, OpenAI's command-line agent (like Claude accounts go through Claude
# Code). Every other provider is reached through the OpenAI Chat Completions API, which OpenAI, Gemini,
# Mistral, DeepSeek, xAI, Groq, OpenRouter and the local servers (Ollama, LM Studio) all offer.

PROVIDERS = {  # key -> (name, base URL, needs a key, page to get a key or the app)
    "openai": ("OpenAI", "https://api.openai.com/v1", True, "https://platform.openai.com/api-keys"),
    "gemini": ("Google Gemini", "https://generativelanguage.googleapis.com/v1beta/openai", True,
               "https://aistudio.google.com/apikey"),
    "mistral": ("Mistral", "https://api.mistral.ai/v1", True, "https://console.mistral.ai/api-keys"),
    "deepseek": ("DeepSeek", "https://api.deepseek.com/v1", True, "https://platform.deepseek.com/api_keys"),
    "xai": ("xAI Grok", "https://api.x.ai/v1", True, "https://console.x.ai"),
    "groq": ("Groq", "https://api.groq.com/openai/v1", True, "https://console.groq.com/keys"),
    "openrouter": ("OpenRouter", "https://openrouter.ai/api/v1", True, "https://openrouter.ai/settings/keys"),
    "ollama": ("Ollama", "http://localhost:11434/v1", False, "https://ollama.com/download"),
    "lmstudio": ("LM Studio", "http://localhost:1234/v1", False, "https://lmstudio.ai"),
    "custom": ("", "", False, ""),  # any other OpenAI-compatible server; the key is optional
}
CLAUDE_BACKENDS = ("cli", "api")
BACKENDS = CLAUDE_BACKENDS + ("codex",) + tuple(PROVIDERS)
LOCAL_PROVIDERS = ("ollama", "lmstudio")
MODEL_ID = re.compile(r"^[\w.:/\-]{1,120}$")
# Model ids that cannot write a summary (or are much costlier tools), skipped when choosing one.
NOT_CHAT = re.compile(r"embed|audio|tts|whisper|transcri|realtime|image|dall-e|moderation|search|rerank|"
                      r"guard|ocr|codex|computer|vision-preview|-instruct-\d", re.I)
UNSTABLE = re.compile(r"preview|exp|beta|alpha|\d{4}-\d{2}-\d{2}|\d{8}|-\d{4}$", re.I)
# With no model chosen, prefer the provider's small, cheap model: a summary does not need more.
PREFERRED = ("mini", "flash", "small", "chat", "fast", "instant", "haiku")
CODEX_RULES = ("Answer from the text below only. Do not run commands, read files or browse the web: "
               "reply directly with the answer.\n\n")
_auto_models = {}
_store_codex = []


def provider_name(backend):
    if backend in CLAUDE_BACKENDS:
        return "Claude"
    if backend == "codex":
        return "ChatGPT"
    return PROVIDERS.get(backend, ("",))[0]


def ai_key(cfg, backend=None):
    backend = backend or cfg.get("backend", "cli")
    if backend == "api":
        return cfg.get("api_key", "")
    return (cfg.get("keys") or {}).get(backend, "")


def ai_model(cfg, backend=None):
    """The model chosen in Settings for this backend ("" = choose one automatically)."""
    backend = backend or cfg.get("backend", "cli")
    if backend in CLAUDE_BACKENDS:
        return cfg.get("model", "haiku")
    return (cfg.get("models") or {}).get(backend, "").strip()


def base_url(cfg, backend=None):
    backend = backend or cfg.get("backend", "cli")
    url = cfg.get("base_url", "") if backend == "custom" else PROVIDERS.get(backend, ("", ""))[1]
    return (url or "").strip().rstrip("/")


def missing_setup(cfg):
    """(i18n key, kwargs) of what is missing before this connection can work, or None."""
    b = cfg.get("backend", "cli")
    if b == "cli":
        return None if find_claude(cfg.get("claude_path", "")) else ("err_no_claude", {})
    if b == "api":
        return None if cfg.get("api_key") else ("err_no_key", {})
    if b == "codex":
        return None if find_codex(cfg.get("codex_path", "")) else ("err_no_codex", {})
    if b not in PROVIDERS:
        return ("err_no_claude", {})
    if b == "custom" and not re.match(r"^https?://", base_url(cfg)):
        return ("err_no_url", {})
    if PROVIDERS[b][2] and not ai_key(cfg):
        return ("err_ai_no_key", {"name": provider_name(b)})
    return None


def _model_rank(model_id):
    numbers = tuple(int(n) for n in re.findall(r"\d+", model_id.split("/")[-1])[:3])
    return numbers, -len(model_id)


def pick_model(ids):
    """The model to use when none is chosen: the newest small one, else the newest of any size."""
    chat = [i for i in ids if not NOT_CHAT.search(i)] or list(ids)
    for pool in ([i for i in chat if not UNSTABLE.search(i)], chat):
        for word in PREFERRED:
            hits = [i for i in pool if re.search(rf"(^|[-_.:/]){word}($|[-_.:])", i, re.I)]
            if hits:
                return max(hits, key=_model_rank)
    return max(chat, key=_model_rank) if chat else ""


def _error_detail(e):
    """(message, error code) of an HTTP error, without keys: some servers repeat the one they got."""
    try:
        data = json.loads(e.read().decode("utf-8", "replace"))
    except Exception:
        return storage.redact(e), ""
    if isinstance(data, list) and data:
        data = data[0]
    detail, code = data, ""
    if isinstance(data, dict):
        err = data.get("error", data)
        if isinstance(err, dict):
            detail = err.get("message") or err.get("detail") or err
            more = err.get("details")
            code = more.get("error_code") if isinstance(more, dict) else err.get("code")
        else:
            detail = data.get("message") or data.get("detail") or err
    return storage.redact(detail), code if isinstance(code, str) else ""


def _openai_request(cfg, path, body=None, timeout=600):
    b = cfg.get("backend")
    name, url = provider_name(b) or base_url(cfg), base_url(cfg)
    headers = {"content-type": "application/json", "user-agent": f"{APP_NAME}/{__version__}"}
    if ai_key(cfg):
        headers["authorization"] = "Bearer " + _checked_key(ai_key(cfg), name)
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(url + path, data=data, headers=headers)

    def status_error(code, detail):
        if code in (401, 403):
            return UserError("err_ai_key", name=name)
        return UserError("err_ai_rate", name=name) if code == 429 else UserError("err_ai", name=name, detail=detail)

    if b in LOCAL_PROVIDERS or b == "custom" and re.match(r"^https?://(localhost|127\.|\[::1\])", url):
        return _request_json(req, name, timeout, status_error, "err_ai_local", {"name": name, "url": url})
    return _request_json(req, name, timeout, status_error)


def list_models(cfg):
    """Model ids the provider offers, sorted."""
    data = _openai_request(cfg, "/models", timeout=30)
    items = (data.get("data") or data.get("models") or []) if isinstance(data, dict) else []
    ids = {str(m.get("id") or m.get("name") or "") for m in items if isinstance(m, dict)}
    return sorted(i[7:] if i.startswith("models/") else i for i in ids if i)


def resolve_model(cfg):
    model = ai_model(cfg)
    if model:
        if not MODEL_ID.match(model):
            raise UserError("err_ai_model", model=model)
        return model
    key = (cfg.get("backend"), base_url(cfg))
    if key not in _auto_models:
        chosen = pick_model(list_models(cfg))
        if not chosen:
            raise UserError("err_ai_no_model", name=provider_name(cfg.get("backend")) or base_url(cfg))
        log.info("Using model %s", chosen)
        _auto_models[key] = chosen
    return _auto_models[key]


def _openai_content(content):
    if isinstance(content, str):
        return content
    out = []
    for b in content:
        if b.get("type") == "image":
            src = b["source"]
            out.append({"type": "image_url", "image_url": {"url": f"data:{src['media_type']};base64,{src['data']}"}})
        else:
            out.append({"type": "text", "text": b.get("text", "")})
    return out


def call_openai(system, content, cfg, token):
    model = resolve_model(cfg)
    body = {"model": model, "messages": [{"role": "system", "content": system},
                                         {"role": "user", "content": _openai_content(content)}]}
    data = _openai_request(cfg, "/chat/completions", body)
    token.check()
    name = provider_name(cfg.get("backend")) or base_url(cfg)
    if not isinstance(data, dict):
        raise UserError("err_ai_json", name=name)
    choice = (data.get("choices") or [{}])[0]
    if not choice and data.get("error"):  # some servers report an error with HTTP 200
        err = data["error"]
        raise UserError("err_ai", name=name,
                        detail=storage.redact(err.get("message") or err if isinstance(err, dict) else err)[:300])
    message = choice.get("message") or {}
    text = message.get("content") or ""
    if isinstance(text, list):
        text = "".join(p.get("text", "") for p in text if isinstance(p, dict))
    text = re.sub(r"<think>.*?(</think>|\Z)", "", text, flags=re.S)  # local reasoning models
    reason = "refusal" if message.get("refusal") else choice.get("finish_reason")
    text = finish_answer(text, reason, name)
    u = data.get("usage") or {}
    return text, (u.get("prompt_tokens") or 0) + (u.get("completion_tokens") or 0)


# ---------- ChatGPT (Codex) ----------

def codex_candidates():
    home = os.path.expanduser("~")
    if IS_WIN:
        roaming = os.environ.get("APPDATA", "")
        return [os.path.join(home, ".local", "bin", "codex.exe"), os.path.join(roaming, "npm", "codex.cmd"),
                os.path.join(home, ".local", "bin", "codex.cmd")]
    return [os.path.join(home, ".local", "bin", "codex"), "/usr/local/bin/codex",
            os.path.join(home, ".npm-global", "bin", "codex")]


def store_codex():
    """codex.exe inside the Codex app from the Microsoft Store, whose folder cannot be listed."""
    if not IS_WIN:
        return None
    if not _store_codex:
        path = None
        try:
            r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command",
                                "(Get-AppxPackage -Name OpenAI.Codex).InstallLocation"],
                               capture_output=True, timeout=20, creationflags=NO_WINDOW)
            loc = r.stdout.decode("utf-8", "replace").strip()
            exe = os.path.join(loc, "app", "resources", "codex.exe") if loc else ""
            path = exe if exe and os.path.isfile(exe) else None
        except (OSError, subprocess.SubprocessError):
            log.exception("Could not look for the Codex app")
        _store_codex.append(path)
    return _store_codex[0]


def find_codex(custom=""):
    if custom and os.path.isfile(custom):
        return custom
    found = [p for p in [shutil.which("codex")] + codex_candidates() if p and os.path.isfile(p)]
    exe = next((p for p in found if not p.lower().endswith((".cmd", ".bat"))), None)
    # A .exe takes long command lines (one argument per frame in Visual mode); cmd.exe does not.
    return exe or store_codex() or (found[0] if found else None)


def codex_logged_in(codex):
    """True or False, or None when Codex cannot tell."""
    try:
        r = subprocess.run([codex, "login", "status"], capture_output=True, timeout=30,
                           cwd=tempfile.gettempdir(), creationflags=NO_WINDOW)
    except (OSError, subprocess.SubprocessError):
        log.exception("codex login status failed")
        return None
    text = (r.stdout + r.stderr).decode("utf-8", "replace").lower()
    if "not logged in" in text:
        return False
    return True if r.returncode == 0 and "logged in" in text else None


class CodexLogin:
    """Runs `codex login`, which opens the browser to sign in with a ChatGPT account."""

    def __init__(self, codex):
        self.codex, self.url, self.proc = codex, None, None

    def start(self):
        self.proc = subprocess.Popen([self.codex, "login"], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                     stderr=subprocess.STDOUT, cwd=tempfile.gettempdir(), creationflags=NO_WINDOW)
        _children.add(self.proc)
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self):
        for raw in self.proc.stdout:
            m = re.search(r"https://\S+", raw.decode("utf-8", "replace"))
            if m and not self.url:
                self.url = m.group(0).rstrip(".,)")

    def send_code(self, code):
        pass

    def cancel(self):
        if self.proc and self.proc.poll() is None:
            self.proc.kill()
        _children.discard(self.proc)

    def wait(self, token, timeout=900):
        start = time.monotonic()
        try:
            while time.monotonic() - start < timeout:
                if token.event.wait(2):
                    raise Cancelled()
                if self.proc.poll() is not None:
                    return bool(codex_logged_in(self.codex))
            return False
        finally:
            self.cancel()


def parse_codex_output(out):
    """(final answer, tokens, error) from the JSON lines of `codex exec --json`."""
    text, tokens, error = "", 0, ""
    for line in out.splitlines():
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        if not isinstance(ev, dict):
            continue
        kind, item = ev.get("type"), ev.get("item") or {}
        if kind == "item.completed" and item.get("type") == "agent_message":
            text = item.get("text") or text
        elif kind == "item.completed" and item.get("type") == "error" and item.get("severity") != "warning":
            error = item.get("message") or error
        elif kind == "turn.completed":
            u = ev.get("usage") or {}
            tokens += (u.get("input_tokens") or 0) + (u.get("output_tokens") or 0)
        elif kind in ("turn.failed", "error"):
            err = ev.get("error") if kind == "turn.failed" else ev
            error = (err or {}).get("message") or error
    return text.strip(), tokens, error


def call_codex(system, content, codex, model, token):
    import base64

    if model and not MODEL_ID.match(model):
        raise UserError("err_ai_model", model=model)
    with temp_folder("shin_codex_") as tmp:
        parts, images = [], []
        for b in content if isinstance(content, list) else [{"type": "text", "text": content}]:
            if b.get("type") == "image":
                path = os.path.join(tmp, f"{len(images) + 1:03d}.jpg")
                with open(path, "wb") as f:
                    f.write(base64.b64decode(b["source"]["data"]))
                images.append(path)
                parts.append(f"[Attached image {len(images)}]")
            else:
                parts.append(b.get("text", ""))
        cmd = [codex, "exec", "--json", "--skip-git-repo-check", "--ephemeral", "--ignore-user-config",
               "--ignore-rules", "--sandbox", "read-only", "--color", "never", "-C", tmp,
               "-c", "features.shell_tool=false", "-c", "web_search=disabled"]
        if model:
            cmd += ["-m", model]
        for path in images:
            cmd.append("--image=" + path)
        cmd.append("-")
        prompt = CODEX_RULES + system + "\n\n" + "\n".join(parts)
        code, out, err = run_child(cmd, prompt.encode("utf-8"), token, cwd=tmp, env=dict(os.environ, NO_COLOR="1"))
    text, tokens, error = parse_codex_output(out)
    if not error and (text or not code):
        return finish_answer(text, None, "ChatGPT"), tokens
    plain = "\n".join(line for line in out.splitlines() if not line.lstrip().startswith("{"))  # not its events
    detail = storage.redact((error or err.strip() or plain).strip())
    log.error("Codex failed (%s): %s", code, detail[:2000])
    if re.search(r"log ?in|auth|401|unauthori", detail, re.I):
        raise UserError("err_codex_login")
    raise UserError("err_ai", name="ChatGPT", detail=detail[-300:] or str(code))


def call_ai(system, content, cfg, token):
    """Send one request to the AI chosen in Settings: (text, tokens used). The text is a Partial if the
    AI could not finish it. Tries again by itself when the server is busy or the connection drops."""
    return with_retries(lambda: _call_ai(system, content, cfg, token), token)


def _call_ai(system, content, cfg, token):
    b = cfg.get("backend", "cli")
    if b in CLAUDE_BACKENDS:
        return call_claude(system, content, cfg, token)
    missing = missing_setup(cfg)
    if missing:
        raise UserError(missing[0], **missing[1])
    if b == "codex":
        return call_codex(system, content, find_codex(cfg.get("codex_path", "")), ai_model(cfg), token)
    return call_openai(system, content, cfg, token)


def model_label(cfg):
    return ai_model(cfg) or _auto_models.get((cfg.get("backend"), base_url(cfg)), "")


def test_connection(cfg, token):
    text, _ = call_ai("Reply with exactly: OK", "ping", cfg, token)
    return text


def _take_notes(system, content, cfg, token, done):
    """Notes of one part of a long video. `done` keeps the finished ones, so that trying again after a
    failure does not pay for them twice. Each AI and model has its own: they are not mixed in a summary."""
    import hashlib

    key = [cfg.get("backend", "cli"), base_url(cfg), ai_model(cfg), system, content]
    key = hashlib.sha256(json.dumps(key).encode("utf-8")).hexdigest()
    if key not in done:
        note, used = call_ai(system, content, cfg, token)
        if isinstance(note, Partial):
            return note, used
        done[key] = note, used
    return done[key]


def _combine(system, info, notes, cfg, token):
    final, used = call_ai(system, build_input(info, "\n\n".join(notes), "NOTES FROM EACH PART OF THE VIDEO"),
                          cfg, token)
    if any(isinstance(n, Partial) for n in notes):  # part of the video is missing from the summary
        final = Partial(final)
    return final, used


def summarize(info, text, cfg, length, token, status, frames=None, segments=None, done=None):
    """Return (summary, tokens). With frames (visual mode) the frames go with the transcript.
    A transcript-only summary may start with NEEDS_VISUAL: see split_visual_hint(). An incomplete one is
    a Partial. done: a dict that keeps the finished parts of a long video between attempts."""
    done = {} if done is None else done
    lang = output_language(cfg["summary_lang"], cfg["ui_lang"])
    if frames is not None:
        return summarize_visual(info, text, segments or [], frames, cfg, length, lang, token, status, done)
    system = summary_prompt(length, lang)
    if len(text) <= CHUNK_CHARS:
        status("st_summarizing")
        return call_ai(system, f"{TASK_SUMMARY}\n\n{build_input(info, text)}", cfg, token)
    parts = [text[i:i + CHUNK_CHARS] for i in range(0, len(text), CHUNK_CHARS)]
    notes, total = [], 0
    for i, part in enumerate(parts, 1):
        status("st_part", i=i, n=len(parts))
        note, used = _take_notes(partial_prompt(lang), build_input(info, part, f"TRANSCRIPT, PART {i} OF {len(parts)}"),
                                 cfg, token, done)
        notes.append(note)
        total += used
    status("st_combining")
    final, used = _combine(system, info, notes, cfg, token)
    return final, total + used


def summarize_visual(info, text, segments, frames, cfg, length, lang, token, status, done):
    system = summary_prompt(length, lang, visual=True)
    header = {"type": "text", "text": video_header(info)}
    task = {"type": "text", "text": TASK_SUMMARY}
    parts = split_blocks(visual_blocks(text, segments, frames))
    if len(parts) == 1:
        status("st_summarizing")
        return call_ai(system, [task, header] + parts[0], cfg, token)
    notes, total = [], 0
    for i, part in enumerate(parts, 1):
        status("st_part", i=i, n=len(parts))
        label = {"type": "text", "text": f"PART {i} OF {len(parts)} OF THE VIDEO:"}
        note, used = _take_notes(partial_prompt(lang, visual=True), [header, label] + part, cfg, token, done)
        notes.append(note)
        total += used
    status("st_combining")
    final, used = _combine(system, info, notes, cfg, token)
    return final, total + used


def ask(entry, question, cfg, token):
    """Answer from the transcript, or from the summary when the video has none (Visual mode)."""
    lang = output_language(cfg["summary_lang"], cfg["ui_lang"])
    info = {"title": entry.get("title"), "channel": entry.get("channel"), "duration_string": entry.get("duration")}
    text = (entry.get("transcript") or "").strip()
    source = "transcript" if text else "summary"
    text = (text or entry.get("summary") or "")[:3 * CHUNK_CHARS]
    content = build_input(info, text, source.upper()) + f"\n\nQUESTION:\n{question}"
    return call_ai(ask_prompt(lang, source), content, cfg, token)


# ---------- updates ----------

INSTALLER_ASSET = re.compile(r"^ShinSetup\.exe$")
# installer.iss tells the app's own update by /SILENT, and starts the app again when it finishes.
UPDATE_ARGS = ["/SILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/CLOSEAPPLICATIONS"]
UPDATE_DIR_PREFIX = "shin_update_"


def can_self_update():
    """Only the installed Windows app updates itself; from source it opens the release page."""
    return IS_WIN and bool(getattr(sys, "frozen", False))


def parse_release(data):
    """Newer release from a GitHub 'latest release' response, or None.

    Returns {"version", "page", "asset_url", "size", "sha256"}; asset_url is None when the
    release has no Windows installer attached.
    """
    latest = data.get("tag_name", "")
    if parse_version(latest) <= parse_version(__version__):
        return None
    asset = next((a for a in data.get("assets") or [] if INSTALLER_ASSET.match(a.get("name", ""))), None)
    digest = (asset or {}).get("digest") or ""
    return {"version": latest.lstrip("v"), "page": data.get("html_url"),
            "asset_url": asset and asset.get("browser_download_url"), "size": (asset or {}).get("size", 0),
            "sha256": digest[7:].lower() if digest.startswith("sha256:") else None}


def check_update():
    """Return the newer release on GitHub (see parse_release), or None. Never raises."""
    try:
        req = urllib.request.Request(f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest",
                                     headers={"user-agent": f"{APP_NAME}/{__version__}",
                                              "accept": "application/vnd.github+json"})
        with urllib.request.urlopen(req, timeout=10) as r:
            return parse_release(json.loads(r.read().decode("utf-8")))
    except Exception as e:
        log.info("Update check skipped: %s", e)
    return None


def download_update(update, progress, token):
    """Download the installer to a new temp folder, check its size and SHA-256, and return its path."""
    import hashlib

    folder = tempfile.mkdtemp(prefix=UPDATE_DIR_PREFIX)
    path = os.path.join(folder, "ShinSetup.exe")
    digest, done = hashlib.sha256(), 0
    try:
        open(os.path.join(folder, TEMP_MARK), "wb").close()
        req = urllib.request.Request(update["asset_url"], headers={"user-agent": f"{APP_NAME}/{__version__}"})
        with urllib.request.urlopen(req, timeout=60) as r, open(path, "wb") as f:
            total = update.get("size") or int(r.headers.get("content-length") or 0)
            while True:
                token.check()
                chunk = r.read(1 << 20)
                if not chunk:
                    break
                f.write(chunk)
                digest.update(chunk)
                done += len(chunk)
                if total:
                    progress(min(99, done * 100 // total))
        if update.get("size") and done != update["size"]:
            raise UserError("err_update_download")
        if update.get("sha256") and digest.hexdigest() != update["sha256"]:
            log.error("Update checksum mismatch: %s", digest.hexdigest())
            raise UserError("err_update_download")
        return path
    except (Cancelled, UserError):
        shutil.rmtree(folder, ignore_errors=True)
        raise
    except Exception:
        log.exception("Update download failed")
        shutil.rmtree(folder, ignore_errors=True)
        raise UserError("err_update_download")


def install_update(path):
    """Start the installer, detached, so it can replace the app once the app has quit."""
    flags = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    subprocess.Popen([path] + UPDATE_ARGS, creationflags=flags, close_fds=True)
    log.info("Started the update installer %s", path)


def clean_old_updates():
    """Delete installers left behind by earlier updates. Only Shin's folders: the marked ones, and those
    of versions up to 1.4.1, which had no mark and hold nothing but ShinSetup.exe."""
    for folder in glob.glob(os.path.join(glob.escape(tempfile.gettempdir()), UPDATE_DIR_PREFIX + "*")):
        try:
            if _is_link(folder):
                continue
            names = os.listdir(folder)
        except OSError:
            continue
        if TEMP_MARK in names or names == ["ShinSetup.exe"]:
            shutil.rmtree(folder, ignore_errors=True)
