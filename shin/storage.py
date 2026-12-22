"""Settings, history, secrets and logging. Everything stays on this computer."""
import base64
import json
import locale
import logging
import logging.handlers
import os
import shutil
import sys

from . import APP_NAME

IS_WIN = sys.platform == "win32"
IS_MAC = sys.platform == "darwin"
HISTORY_MAX = 500
log = logging.getLogger("shin")


def data_dir():
    if IS_WIN:
        base = os.environ.get("APPDATA") or os.path.expanduser("~")
    elif IS_MAC:
        base = os.path.expanduser("~/Library/Application Support")
    else:
        base = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
    path = os.path.join(base, APP_NAME)
    os.makedirs(path, exist_ok=True)
    return path


def cache_dir():
    """Downloaded things that can be fetched again (the up-to-date yt-dlp): %LOCALAPPDATA% on Windows."""
    if IS_WIN:
        base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    elif IS_MAC:
        base = os.path.expanduser("~/Library/Caches")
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
    """Copy settings and history from the app's former names, once (the newest one that has them)."""
    if not IS_WIN:
        return
    for old_name in LEGACY_NAMES:
        old = os.path.join(os.environ.get("APPDATA", ""), old_name)
        for name in ("config.json", "history.json"):
            src, dst = os.path.join(old, name), os.path.join(data_dir(), name)
            if os.path.isfile(src) and not os.path.exists(dst):
                shutil.copyfile(src, dst)
                log.info("Migrated %s from %s", name, old_name)


# ---------- secrets ----------
# Windows: DPAPI (bound to the current Windows user). macOS: the login Keychain.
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
    return IS_WIN or IS_MAC


def store_secret(value, name="api_key"):
    if not value:
        return ""
    if IS_WIN:
        return "dpapi:" + base64.b64encode(_dpapi(value.encode(), True)).decode()
    if IS_MAC:
        import keyring
        keyring.set_password(APP_NAME, name, value)
        return "keychain:"
    return "plain:" + value


def read_secret(stored, name="api_key"):
    try:
        if not stored:
            return ""
        if stored.startswith("dpapi:"):
            return _dpapi(base64.b64decode(stored[6:]), False).decode()
        if stored.startswith("keychain:"):
            import keyring
            return keyring.get_password(APP_NAME, name) or ""
        if stored.startswith("plain:"):
            return stored[6:]
        return _dpapi(base64.b64decode(stored), False).decode()  # format used up to 1.2.0
    except Exception:
        log.exception("Could not read the stored API key")
        return ""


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


def load_config():
    cfg = dict(DEFAULTS)
    try:
        with open(config_file(), encoding="utf-8") as f:
            cfg.update(json.load(f))
    except (OSError, ValueError):
        pass
    cfg["api_key"] = read_secret(cfg.get("api_key", ""))
    keys = cfg.get("keys") if isinstance(cfg.get("keys"), dict) else {}
    cfg["keys"] = {k: read_secret(v, "key_" + k) for k, v in keys.items() if v}
    if not isinstance(cfg.get("models"), dict):
        cfg["models"] = {}
    if cfg["model"] not in ("haiku", "sonnet", "opus"):  # labels used up to 1.2.0
        cfg["model"] = next((m for m in ("sonnet", "opus") if m in str(cfg["model"]).lower()), "haiku")
    if cfg["ui_lang"] not in ("es", "en"):
        cfg["ui_lang"] = system_language()
    return cfg


def save_config(cfg):
    data = dict(cfg)
    data["api_key"] = store_secret(cfg.get("api_key", ""))
    data["keys"] = {k: store_secret(v, "key_" + k) for k, v in (cfg.get("keys") or {}).items() if v}
    _write_json(config_file(), data)


# ---------- history ----------

def load_history():
    try:
        with open(history_file(), encoding="utf-8") as f:
            items = json.load(f)
        return items if isinstance(items, list) else []
    except (OSError, ValueError):
        return []


def save_history(items):
    _write_json(history_file(), items[:HISTORY_MAX])


def upsert_history(entry):
    items = [it for it in load_history() if it.get("key") != entry["key"]]
    save_history([entry] + items)


def _write_json(path, data):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


# ---------- logging ----------

def setup_logging():
    handler = logging.handlers.RotatingFileHandler(log_file(), maxBytes=1_000_000, backupCount=2,
                                                   encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    root.addHandler(handler)
    sys.excepthook = lambda *exc: log.critical("Unhandled error", exc_info=exc)
