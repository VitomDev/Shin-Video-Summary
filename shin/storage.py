"""Settings, history, secrets and logging. Everything stays on this computer."""
import base64
import glob
import json
import locale
import logging
import logging.handlers
import os
import re
import shutil
import sys
import time

from . import APP_NAME

IS_WIN = sys.platform == "win32"
HISTORY_MAX = 500
log = logging.getLogger("shin")


def data_dir():
    if IS_WIN:
        base = os.environ.get("APPDATA") or os.path.expanduser("~")
    else:
        base = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
    path = os.path.join(base, APP_NAME)
    os.makedirs(path, exist_ok=True)
    return path


def cache_dir():
    """Downloaded things that can be fetched again (the up-to-date yt-dlp): %LOCALAPPDATA% on Windows."""
    if IS_WIN:
        base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    else:
        base = os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache")
    path = os.path.join(base, APP_NAME)
    os.makedirs(path, exist_ok=True)
    return path


def config_file():
    return os.path.join(data_dir(), "config.json")


def history_file():
    return os.path.join(data_dir(), "history.json")


def log_file():
    return os.path.join(data_dir(), "app.log")


LEGACY_NAMES = ("Destil Video", "Resumidor")  # former names of the app, newest first


def migrate_legacy():
    """Copy settings and history from the app's former names, once (the newest one that has them). Not when
    the file is missing because it was damaged and set aside: the old copy would pass for the current one."""
    if not IS_WIN:
        return
    for old_name in LEGACY_NAMES:
        old = os.path.join(os.environ.get("APPDATA", ""), old_name)
        for name in ("config.json", "history.json"):
            src, dst = os.path.join(old, name), os.path.join(data_dir(), name)
            if os.path.isfile(src) and not os.path.exists(dst) and not glob.glob(glob.escape(dst) + "*.bad"):
                shutil.copyfile(src, dst)
                log.info("Migrated %s from %s", name, old_name)


# ---------- secrets ----------
# Windows: DPAPI (bound to the current Windows user).
# Elsewhere: stored as-is, and the UI says so.

def _dpapi(data, encrypt):
    import ctypes
    import ctypes.wintypes as wt

    class Blob(ctypes.Structure):
        _fields_ = [("cbData", wt.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

    fn = ctypes.windll.crypt32.CryptProtectData if encrypt else ctypes.windll.crypt32.CryptUnprotectData
    buf = ctypes.create_string_buffer(data, len(data))
    src, dst = Blob(len(data), buf), Blob()
    if not fn(ctypes.byref(src), None, None, None, None, 0, ctypes.byref(dst)):
        raise OSError("DPAPI failed")
    out = ctypes.string_at(dst.pbData, dst.cbData)
    ctypes.windll.kernel32.LocalFree(dst.pbData)
    return out


def secrets_are_encrypted():
    return IS_WIN


_hidden = set()  # keys seen in this run: never written to a log or an error message
_KEY_SHAPES = re.compile(r"\b(?:sk|gsk|xai|pk|rk)-[\w*.\-]{6,}|\bgsk_\w{6,}|\bAIza[\w\-]{10,}|(?<=Bearer )\S+")


def clean_key(value):
    """An API key without the spaces, line breaks and invisible characters that come along when pasting."""
    return "".join((value or "").split()).translate({0x200B: None, 0x200C: None, 0x200D: None, 0x2060: None, 0xFEFF: None})


def key_is_valid(key):
    """Keys travel in an HTTP header: only visible ASCII characters."""
    return all("!" <= c <= "~" for c in key)


def hide_secret(key):
    if key and len(key) >= 8:
        _hidden.add(key)


def redact(text):
    text = str(text)
    for key in sorted(_hidden, key=len, reverse=True):
        text = text.replace(key, "[key]")
    return _KEY_SHAPES.sub("[key]", text)


def store_secret(value, name="api_key"):
    if not value:
        return ""
    if IS_WIN:
        return "dpapi:" + base64.b64encode(_dpapi(value.encode(), True)).decode()
    return "plain:" + value


_unreadable_secrets = {}  # name -> stored text that could not be decrypted: kept as it is when saving


def read_secret(stored, name="api_key"):
    _unreadable_secrets.pop(name, None)
    try:
        if not stored:
            return ""
        if stored.startswith("dpapi:"):
            return _dpapi(base64.b64decode(stored[6:]), False).decode()
        if stored.startswith("plain:"):
            return stored[6:]
        return _dpapi(base64.b64decode(stored), False).decode()  # format used up to 1.2.0
    except Exception:
        log.exception("Could not read the stored API key")
        if isinstance(stored, str):
            _unreadable_secrets[name] = stored
        return ""


# ---------- files ----------

class StorageError(OSError):
    """A file that exists but cannot be read or replaced now (locked, no permission...)."""


damaged = []  # names of the damaged files set aside in this run, for the interface to report
FILE_TRIES, FILE_WAIT = 5, 0.1  # antivirus and sync programs lock files for an instant


def _patiently(action):
    """Run a file operation, trying again for a moment while another program has the file."""
    for left in range(FILE_TRIES - 1, -1, -1):
        try:
            return action()
        except FileNotFoundError:
            raise
        except OSError:
            if not left:
                raise
            time.sleep(FILE_WAIT)


def _read_json(path, kind):
    """The content of a JSON file, or None if there is none. A damaged file (not JSON, or not a `kind`)
    is renamed to .bad, never deleted. Raises StorageError if the file is there but cannot be read, so
    that nobody mistakes it for a missing one and overwrites it."""
    def read():
        with open(path, "rb") as f:
            return f.read()

    try:
        raw = _patiently(read)
    except FileNotFoundError:
        return None
    except OSError as e:
        log.error("Could not read %s: %s", os.path.basename(path), e)
        raise StorageError(str(e)) from e
    try:
        data = json.loads(raw.decode("utf-8-sig"))
        if isinstance(data, kind):
            return data
        problem = "unexpected content"
    except (ValueError, RecursionError) as e:
        problem = type(e).__name__
    bad, stamp, n = path + ".bad", time.strftime("%Y%m%d-%H%M%S"), 0
    while os.path.exists(bad):
        n += 1
        bad = f"{path}.{stamp}-{n}.bad"
    try:
        _patiently(lambda: os.rename(path, bad))
    except OSError as e:
        raise StorageError(str(e)) from e
    log.error("%s is damaged (%s): kept as %s", os.path.basename(path), problem, os.path.basename(bad))
    damaged.append(os.path.basename(bad))
    return None


def whole_text(text):
    """Text that can be written as UTF-8: half an emoji (a lone surrogate, as in an answer cut in the
    middle of one) becomes the replacement character, and two halves become the emoji."""
    return text.encode("utf-16-le", "surrogatepass").decode("utf-16-le", "replace")


def _write_json(path, data):
    text = whole_text(json.dumps(data, ensure_ascii=False, indent=1))
    tmp = path + ".tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())  # on disk before it replaces the good copy, in case of a power cut
        _patiently(lambda: os.replace(tmp, path))
    except OSError as e:
        log.error("Could not save %s: %s", os.path.basename(path), e)
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise StorageError(str(e)) from e


# ---------- settings ----------

def system_language():
    names = [locale.getlocale()[0] or ""]
    if IS_WIN:
        try:
            import ctypes
            lang_id = ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF
            return "es" if lang_id == 0x0A else "en"
        except Exception:
            pass
    names.append(os.environ.get("LANG", ""))
    return "es" if any(n.lower().startswith(("es", "spanish")) for n in names) else "en"


DEFAULTS = {
    "backend": "cli", "model": "haiku", "claude_path": "", "api_key": "",
    # Other AI providers: their keys and chosen models by provider, a custom server's address, Codex's path.
    "keys": {}, "models": {}, "base_url": "", "codex_path": "",
    "ui_lang": "", "summary_lang": "app", "length": "normal",
    "use_whisper": True, "check_updates": True, "welcomed": False,
}


_config_unread = False


def config_unread():
    """True while the settings file exists but could not be read: the settings in use are the defaults."""
    return _config_unread


def load_config():
    global _config_unread
    cfg = dict(DEFAULTS)
    try:
        cfg.update(_read_json(config_file(), dict) or {})
        _config_unread = False
    except StorageError:
        _config_unread = True
    _unreadable_secrets.clear()
    cfg["api_key"] = read_secret(cfg.get("api_key", ""))
    keys = cfg.get("keys") if isinstance(cfg.get("keys"), dict) else {}
    cfg["keys"] = {k: read_secret(v, "key_" + k) for k, v in keys.items() if v}
    for key in [cfg["api_key"], *cfg["keys"].values()]:
        hide_secret(key)
    if not isinstance(cfg.get("models"), dict):
        cfg["models"] = {}
    if cfg["model"] not in ("haiku", "sonnet", "opus"):  # labels used up to 1.2.0
        cfg["model"] = next((m for m in ("sonnet", "opus") if m in str(cfg["model"]).lower()), "haiku")
    if cfg["ui_lang"] not in ("es", "en"):
        cfg["ui_lang"] = system_language()
    return cfg


def save_config(cfg):
    """Raises StorageError if it cannot be saved, also when the current file could not be read: writing
    then would replace the user's keys with the defaults."""
    if _config_unread:
        raise StorageError("the current settings could not be read")
    data = dict(cfg)
    api_key = clean_key(cfg.get("api_key", ""))
    keys = {k: clean_key(v) for k, v in (cfg.get("keys") or {}).items()}
    for key in [api_key, *keys.values()]:
        hide_secret(key)
    data["api_key"] = store_secret(api_key) or _unreadable_secrets.get("api_key", "")
    data["keys"] = {n[4:]: v for n, v in _unreadable_secrets.items() if n.startswith("key_")}
    data["keys"].update({k: store_secret(v, "key_" + k) for k, v in keys.items() if v})
    _write_json(config_file(), data)


# ---------- history ----------

def load_history():
    """Newest first. Raises StorageError if the file is there but cannot be read."""
    return _read_json(history_file(), list) or []


def save_history(items):
    _write_json(history_file(), items[:HISTORY_MAX])


def upsert_history(entry):
    items = [it for it in load_history() if it.get("key") != entry["key"]]
    save_history([entry] + items)


def delete_history(entry):
    """Delete one summary from the file as it is now, so newer ones survive. Returns what is left."""
    key = entry.get("key")
    items = [it for it in load_history() if (it.get("key") != key if key else it != entry)]
    save_history(items)
    return items


# ---------- logging ----------

class RedactingFormatter(logging.Formatter):
    """Keeps API keys out of app.log, tracebacks included."""

    def format(self, record):
        return redact(super().format(record))


def setup_logging():
    handler = logging.handlers.RotatingFileHandler(log_file(), maxBytes=1_000_000, backupCount=2,
                                                   encoding="utf-8")
    handler.setFormatter(RedactingFormatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    root.addHandler(handler)
    sys.excepthook = lambda *exc: log.critical("Unhandled error", exc_info=exc)
