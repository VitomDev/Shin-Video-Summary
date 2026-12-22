"""What happens when files, servers and programs fail. The servers are local (127.0.0.1)."""
import http.server
import io
import json
import logging
import os
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

from shin import core, storage

quiet = lambda *a, **k: None


class TempDataTest(unittest.TestCase):
    """A data folder of its own, and short pauses."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        for patch in (mock.patch.object(storage, "data_dir", return_value=self.tmp.name),
                      mock.patch.object(storage, "FILE_WAIT", 0.001),
                      mock.patch.object(storage, "_config_unread", False),
                      mock.patch.object(storage, "_unreadable_secrets", {}),
                      mock.patch.object(storage, "damaged", [])):
            patch.start()
            self.addCleanup(patch.stop)

    def write(self, name, data):
        with open(os.path.join(self.tmp.name, name), "wb") as f:
            f.write(data)

    def read(self, name):
        with open(os.path.join(self.tmp.name, name), "rb") as f:
            return f.read()

    def locked(self, times=10 ** 6):
        """open() for reading fails `times` times, as when another program has the file."""
        real, left = open, [times]

        def fake(path, mode="r", *a, **k):
            if mode == "rb" and str(path).endswith(".json") and left[0] > 0:
                left[0] -= 1
                raise PermissionError(13, "locked")
            return real(path, mode, *a, **k)
        return mock.patch("builtins.open", side_effect=fake)


class FilesTest(TempDataTest):
    def test_missing_files_are_not_an_error(self):
        self.assertEqual(storage.load_history(), [])
        self.assertEqual(storage.load_config()["backend"], "cli")
        self.assertFalse(storage.config_unread())
        self.assertEqual(storage.damaged, [])

    def test_damaged_history_is_set_aside(self):
        for i, data in enumerate((b'[{"key": "a"', b"", b"\xff\xfe\x00", b'{"not": "a list"}')):
            self.write("history.json", data)
            self.assertEqual(storage.load_history(), [])
            self.assertEqual(len(storage.damaged), i + 1)
            self.assertEqual(self.read(storage.damaged[-1]), data)  # kept, and each with its own name
        self.assertEqual(len(set(storage.damaged)), 4)
        self.assertEqual(storage.damaged[0], "history.json.bad")

    def test_damaged_settings_are_set_aside(self):
        self.write("config.json", b'{"api_key": "dpapi:')
        self.assertEqual(storage.load_config()["api_key"], "")
        self.assertEqual(self.read("config.json.bad"), b'{"api_key": "dpapi:')

    def test_bom_is_accepted(self):
        self.write("history.json", b"\xef\xbb\xbf" + b'[{"key": "a"}]')
        self.write("config.json", b"\xef\xbb\xbf" + b'{"backend": "openai"}')
        self.assertEqual(storage.load_history(), [{"key": "a"}])
        self.assertEqual(storage.load_config()["backend"], "openai")
        self.assertEqual(storage.damaged, [])

    def test_short_lock_is_waited_for(self):
        self.write("history.json", b'[{"key": "a"}]')
        with self.locked(times=2):
            self.assertEqual(storage.load_history(), [{"key": "a"}])

    def test_locked_history_is_not_overwritten(self):
        self.write("history.json", b'[{"key": "a"}]')
        with self.locked():
            for action in (storage.load_history, lambda: storage.upsert_history({"key": "b"}),
                           lambda: storage.delete_history({"key": "a"})):
                with self.assertRaises(storage.StorageError):
                    action()
        self.assertEqual(self.read("history.json"), b'[{"key": "a"}]')
        self.assertEqual(storage.damaged, [])

    @unittest.skipUnless(sys.platform == "win32", "Windows file sharing")
    def test_really_locked_file(self):
        import ctypes
        self.write("history.json", b'[{"key": "a"}]')
        k32 = ctypes.WinDLL("kernel32")
        k32.CreateFileW.restype = ctypes.c_void_p
        k32.CloseHandle.argtypes = [ctypes.c_void_p]
        handle = k32.CreateFileW(storage.history_file(), 0x80000000, 0, None, 3, 0, None)  # no sharing
        try:
            with self.assertRaises(storage.StorageError):
                storage.upsert_history({"key": "b"})
        finally:
            k32.CloseHandle(handle)
        self.assertEqual(storage.load_history(), [{"key": "a"}])

    def test_locked_settings_keep_the_keys(self):
        cfg = storage.load_config()
        cfg.update(api_key="secret-value", keys={"openai": "other-secret"})
        storage.save_config(cfg)
        before = self.read("config.json")
        with self.locked():
            cfg = storage.load_config()
        self.assertTrue(storage.config_unread())
        with self.assertRaises(storage.StorageError):  # even once it can be read: these are the defaults
            storage.save_config(cfg)
        self.assertEqual(self.read("config.json"), before)
        cfg = storage.load_config()
        self.assertFalse(storage.config_unread())
        self.assertEqual((cfg["api_key"], cfg["keys"]), ("secret-value", {"openai": "other-secret"}))
        storage.save_config(cfg)

    def test_a_key_that_cannot_be_decrypted_is_kept(self):
        stored = {"api_key": "dpapi:AAAA", "keys": {"openai": "dpapi:BBBB", "gemini": "dpapi:CCCC"}}
        self.write("config.json", json.dumps(stored).encode())
        with mock.patch.object(storage, "_dpapi", side_effect=OSError("DPAPI failed")), self.assertLogs("shin"):
            cfg = storage.load_config()
        self.assertEqual(cfg["api_key"], "")
        cfg["keys"] = {"gemini": "a-new-gemini-key"}
        storage.save_config(cfg)
        saved = json.loads(self.read("config.json"))
        self.assertEqual((saved["api_key"], saved["keys"]["openai"]), ("dpapi:AAAA", "dpapi:BBBB"))
        self.assertEqual(storage.read_secret(saved["keys"]["gemini"]), "a-new-gemini-key")

    def test_failed_save_leaves_the_old_file(self):
        storage.save_history([{"key": "a"}])
        with mock.patch.object(storage.os, "replace", side_effect=PermissionError(13, "in use")), \
                self.assertRaises(storage.StorageError):
            storage.upsert_history({"key": "b"})
        self.assertEqual(storage.load_history(), [{"key": "a"}])
        self.assertEqual(os.listdir(self.tmp.name), ["history.json"])

    def test_written_to_disk_before_replacing(self):
        calls = mock.Mock()
        with mock.patch.object(storage.os, "fsync", calls.fsync), \
                mock.patch.object(storage.os, "replace", calls.replace):
            storage.save_history([])
        self.assertEqual([c[0] for c in calls.mock_calls], ["fsync", "replace"])

    def test_delete_keeps_newer_summaries(self):
        storage.save_history([{"key": "a", "n": 1}, {"key": "b"}])
        shown = storage.load_history()
        storage.upsert_history({"key": "c"})  # finished while the History window was open
        left = storage.delete_history(shown[0])
        self.assertEqual([it["key"] for it in left], ["c", "b"])
        self.assertEqual(storage.load_history(), left)


class KeysTest(unittest.TestCase):
    def test_clean_key(self):
        self.assertEqual(storage.clean_key("  sk-ab\r\ncd\t ef\u00a0\u200b\ufeff\n"), "sk-abcdef")
        self.assertEqual(storage.clean_key(None), "")
        self.assertTrue(storage.key_is_valid("sk-abc_DEF.123"))
        self.assertFalse(storage.key_is_valid("sk-ab\u0441"))  # a Cyrillic letter that looks like a c
        self.assertFalse(storage.key_is_valid("a\x00b"))

    def test_bad_key_is_refused_without_showing_it(self):
        cfg = {"backend": "openai", "keys": {"openai": "secr\u00e9t-key-value"}, "models": {"openai": "m"}}
        with mock.patch.object(core.urllib.request, "urlopen") as send, self.assertRaises(core.UserError) as cm:
            core.call_ai("s", "c", cfg, core.CancelToken())
        send.assert_not_called()
        self.assertEqual(cm.exception.key, "err_key_chars")
        self.assertNotIn("secr", str(cm.exception.kw))

    def test_log_never_has_keys(self):
        storage.hide_secret("my-very-own-key-123")
        out = io.StringIO()
        handler = logging.StreamHandler(out)
        handler.setFormatter(storage.RedactingFormatter("%(message)s"))
        try:
            raise ValueError("Invalid header value b'Bearer my-very-own-key-123'")
        except ValueError:
            handler.handle(logging.LogRecord("shin", 40, "", 0, "sent %s and %s",
                                             ("my-very-own-key-123", "sk-ant-api03-zzzzzz"), sys.exc_info()))
        self.assertNotIn("my-very-own", out.getvalue())
        self.assertNotIn("zzzzzz", out.getvalue())
        self.assertIn("ValueError", out.getvalue())


class Server(http.server.ThreadingHTTPServer):
    """Answers each request with the next of `answers`: (status, body, headers), or "drop" / "cut"."""
    daemon_threads = True

    def handle_error(self, *a):
        pass


class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["content-length"])))
        self.server.seen.append((dict(self.headers), body))
        answer = self.server.answers.pop(0)
        if answer == "drop":  # RemoteDisconnected
            self.connection.shutdown(socket.SHUT_RDWR)
            return
        if answer == "cut":  # IncompleteRead
            self.send_response(200)
            self.send_header("content-length", "1000")
            self.end_headers()
            self.wfile.write(b'{"conte')
            return
        status, data, headers = answer
        data = data if isinstance(data, bytes) else json.dumps(data).encode()
        self.send_response(status)
        for k, v in headers.items():
            self.send_header(k, v)
        self.send_header("content-length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def claude(text="Hi", reason="end_turn"):
    return 200, {"content": [{"type": "thinking", "thinking": ""}] + ([{"type": "text", "text": text}] if text else []),
                 "stop_reason": reason, "usage": {"input_tokens": 5, "output_tokens": 2}}, {}


def chat(text="Hi", reason="stop", **message):
    return 200, {"choices": [{"message": dict(content=text, **message), "finish_reason": reason}],
                 "usage": {"prompt_tokens": 5, "completion_tokens": 2}}, {}


def error(status, message="busy", headers=None, **kw):
    return status, {"error": dict(message=message, **kw)}, headers or {}


class ServerTest(unittest.TestCase):
    KEY = "test-key-0123456789"

    def setUp(self):
        self.server = Server(("127.0.0.1", 0), Handler)
        self.server.seen, self.server.answers = [], []
        threading.Thread(target=self.server.serve_forever, args=(0.01,), daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        real = core.urllib.request.urlopen

        def local(req, timeout=None):  # nothing in these tests leaves this computer
            req.full_url = req.full_url.replace("https://api.anthropic.com", self.url)
            self.assertTrue(req.full_url.startswith(self.url))
            return real(req, timeout=5)

        self.token = core.CancelToken()
        self.pauses = []
        for patch in (mock.patch.object(core.urllib.request, "urlopen", side_effect=local),
                      mock.patch.object(self.token.event, "wait", side_effect=self.pauses.append)):
            patch.start()
            self.addCleanup(patch.stop)
        self.log = self.enterContext(self.assertLogs("shin"))
        logging.getLogger("shin").info("start")

    def call(self, *answers, backend="api"):
        self.server.answers[:] = answers
        cfg = {"backend": backend, "model": "haiku", "api_key": self.KEY, "keys": {"custom": self.KEY},
               "models": {"custom": "m"}, "base_url": self.url + "/v1", "summary_lang": "app", "ui_lang": "en"}
        return core.call_ai("sys", "text", cfg, self.token)

    def fails(self, key, *answers, **kw):
        with self.assertRaises(core.UserError) as cm:
            self.call(*answers, **kw)
        self.assertEqual(cm.exception.key, key)
        self.assertEqual(self.server.answers, [])  # every answer was asked for
        self.assertNotIn(self.KEY, str(cm.exception.kw) + "".join(self.log.output))
        return cm.exception

    # ----- how the answer ended -----

    def test_complete_answer(self):
        text, used = self.call(claude())
        self.assertEqual((text, type(text), used), ("Hi", str, 7))
        body = self.server.seen[0][1]
        self.assertEqual(body["max_tokens"], core.MAX_TOKENS)
        self.assertNotIn("thinking", body)
        self.assertEqual(type(self.call(chat(), backend="custom")[0]), str)

    def test_cut_answers_are_partial(self):
        for backend, answer, reasons in (("api", claude, ("max_tokens", "model_context_window_exceeded")),
                                         ("custom", chat, ("length",))):
            for reason in reasons:
                self.assertIsInstance(self.call(answer("Half", reason), backend=backend)[0], core.Partial)
                self.fails("err_ai_cut", answer("", reason), backend=backend)
        self.fails("err_ai_cut", chat("<think>on and on", "length"), backend="custom")

    def test_empty_and_refused_answers_are_errors(self):
        self.fails("err_ai_empty", claude(""))
        self.fails("err_ai_empty", chat(None), backend="custom")
        self.fails("err_ai_refused", claude("", "refusal"))
        self.fails("err_ai_refused", claude("Some text", "refusal"))
        self.fails("err_ai_refused", chat("", "content_filter"), backend="custom")
        self.fails("err_ai_refused", chat(None, "stop", refusal="No."), backend="custom")

    def test_error_inside_a_good_answer(self):
        e = self.fails("err_ai", (200, {"error": {"message": f"bad key {self.KEY}"}}, {}), backend="custom")
        self.assertEqual(e.kw["detail"], "bad key [key]")

    # ----- trying again -----

    def test_busy_server_and_dropped_connections_are_tried_again(self):
        for backend, good in (("api", claude()), ("custom", chat())):
            for bad in (error(429), error(500), error(503), error(529), "drop", "cut"):
                self.pauses.clear()
                self.assertEqual(self.call(bad, bad, good, backend=backend)[0], "Hi")
                self.assertEqual(self.pauses, list(core.RETRY_WAITS[:2]))

    def test_gives_up_after_a_few_attempts(self):
        attempts = len(core.RETRY_WAITS) + 1
        self.fails("err_api_rate", *[error(429)] * attempts)
        self.fails("err_network", *["drop"] * attempts)
        self.fails("err_ai_local", *["cut"] * attempts, backend="custom")

    def test_retry_after(self):
        self.call(error(429, headers={"retry-after": "7"}), claude())
        self.assertEqual(self.pauses, [7])
        self.pauses.clear()
        from email.utils import formatdate
        self.call(error(529, headers={"retry-after": formatdate(time.time() + 30, usegmt=True)}), claude())
        self.assertTrue(25 < self.pauses[0] <= 30)
        self.fails("err_api_rate", error(429, headers={"retry-after": "3600"}))  # too long: tell the user

    def test_errors_that_do_not_go_away_are_not_tried_again(self):
        self.fails("err_api_key", error(401, f"invalid x-api-key {self.KEY}"))
        self.fails("err_api", error(400))
        self.fails("err_api", error(500, headers={"x-should-retry": "false"}))
        self.fails("err_api_rate", error(429, details={"error_code": "enforced_spend_limit_reached"}))
        self.fails("err_ai_rate", error(429, code="insufficient_quota"), backend="custom")
        self.fails("err_ai_json", (200, b"<html>Sign in to the Wi-Fi</html>", {}))
        self.fails("err_ai_json", (200, b"[]", {}))
        self.fails("err_ai_json", (200, b"\xff\xfe", {}), backend="custom")
        self.assertEqual(self.pauses, [])

    def test_cancel_while_waiting(self):
        self.token.event.wait.side_effect = lambda pause: True
        with self.assertRaises(core.Cancelled):
            self.call(error(429))


class PartsTest(unittest.TestCase):
    cfg = {"summary_lang": "app", "ui_lang": "es", "backend": "api", "model": "haiku", "api_key": "x"}
    text = "a" * core.CHUNK_CHARS + "b" * core.CHUNK_CHARS + "c" * 10

    def summarize(self, answers, done):
        with mock.patch.object(core, "call_claude", side_effect=answers) as call:
            try:
                return core.summarize({"title": "T"}, self.text, self.cfg, "normal", core.CancelToken(), quiet,
                                      done=done), call.call_count
            except core.UserError:
                return None, call.call_count

    def test_finished_parts_are_not_paid_twice(self):
        done = {}
        self.assertEqual(self.summarize([("1", 5), core.UserError("err_network")], done), (None, 2))
        self.assertEqual(self.summarize([("2", 5), ("3", 5), core.UserError("err_network")], done), (None, 3))
        self.assertEqual(self.summarize([("final", 5)], done), (("final", 20), 1))

    def test_a_cut_part_makes_the_summary_incomplete(self):
        (text, _), _ = self.summarize([("1", 5), (core.Partial("2"), 5), ("3", 5), ("final", 5)], {})
        self.assertIsInstance(text, core.Partial)
        clean, hint = core.split_visual_hint(core.Partial(core.NEEDS_VISUAL + "\nx"))
        self.assertEqual((clean, type(clean), hint), ("x", core.Partial, True))


class AskTest(unittest.TestCase):
    def ask(self, entry):
        with mock.patch.object(core, "call_ai", return_value=("A", 1)) as call:
            core.ask(entry, "Why?", {"summary_lang": "app", "ui_lang": "en"}, None)
        return call.call_args[0][:2]

    def test_transcript_or_summary(self):
        system, content = self.ask({"title": "T", "transcript": "said", "summary": "summed"})
        self.assertIn("TRANSCRIPT:\nsaid", content)
        self.assertNotIn("summed", content)
        for transcript in ({"transcript": ""}, {"transcript": None}, {}):
            system, content = self.ask({"title": "T", "summary": "summed", **transcript})
            self.assertIn("SUMMARY:\nsummed", content)
            self.assertIn("only its summary", system)


class CaptionsTest(unittest.TestCase):
    def fmt(self, url):
        return [{"ext": "json3", "url": url}]

    def test_own_language_first(self):
        info = {"language": "es", "subtitles": {"en": self.fmt("human-en")},
                "automatic_captions": {"en": self.fmt("auto-en"), "es-orig": self.fmt("auto-es")}}
        self.assertEqual(core.pick_track(info), "auto-es")
        info["language"] = None  # known from the -orig track
        self.assertEqual(core.pick_track(info), "auto-es")
        info["subtitles"]["es-MX"] = self.fmt("human-es")
        self.assertEqual(core.pick_track(info), "human-es")
        self.assertEqual(core.pick_track({"language": "ja", "subtitles": {"en": self.fmt("human-en")},
                                          "automatic_captions": {"es": self.fmt("auto-es")}}), "human-en")

    def get(self, answer, **kw):
        info = {"language": "es", "subtitles": {"es": self.fmt("u")}}
        ydl = mock.MagicMock()
        ydl.__enter__.return_value = ydl
        ydl.__exit__.return_value = False
        ydl.extract_info.return_value = info
        ydl.urlopen.side_effect = answer if isinstance(answer, Exception) else None
        ydl.urlopen.return_value.read.return_value = answer
        with mock.patch("yt_dlp.YoutubeDL", return_value=ydl), mock.patch.object(core, "ydl_opts", return_value={}), \
                mock.patch.object(core, "whisper_text", return_value=("heard", [(0, "heard")])) as whisper:
            return core.get_transcript("link", quiet, core.CancelToken(), **kw)[1], whisper.call_count

    def test_failed_download_falls_through_to_whisper(self):
        from yt_dlp.networking.exceptions import HTTPError, TransportError
        response = mock.Mock(status=429, reason="Too Many Requests", url="u")
        for bad in (HTTPError(response), TransportError("reset"), b"<html>", b"", b"[1]", b'"x"', b"\xff"):
            self.assertEqual(self.get(bad, use_whisper=True), ("heard", 1), bad)
            for need_speech in (True, False):
                with self.assertRaises(core.UserError) as cm:
                    self.get(bad, use_whisper=False, need_speech=need_speech)
                self.assertEqual(cm.exception.key, "err_captions")

    def test_good_captions(self):
        good = json.dumps({"events": [{"segs": [{"utf8": "hola " * 60}]}]}).encode()
        text, calls = self.get(good, use_whisper=True)
        self.assertEqual((text[:9], calls), ("hola hola", 0))


FAKE_CLI = r'''
import json, os, subprocess, sys, time
args = sys.argv[1:]
if "--hang" in os.environ.get("FAKE", ""):
    with open(os.environ["FAKE_PID"], "w") as f:
        f.write(str(os.getpid()))
    time.sleep(60)
prompt = args[args.index("--system-prompt-file") + 1] if "--system-prompt-file" in args else None
system = open(prompt, encoding="utf-8", newline="").read() if prompt else None
print(json.dumps({"type": "result", "stop_reason": os.environ.get("FAKE_STOP", "end_turn"), "usage": {},
                  "result": json.dumps({"args": args, "system": system, "stdin": sys.stdin.buffer.read().decode("utf-8")})}))
'''


@unittest.skipUnless(sys.platform == "win32", "npm's .cmd launchers are Windows-only")
class ShimTest(unittest.TestCase):
    """A real claude.cmd like the one npm makes, and temporary folders with awkward names."""

    def setUp(self):
        root = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(root.cleanup)
        self.root = root.name
        self.temp = os.path.join(self.root, "a & b (100%) ñ")
        os.mkdir(self.temp)
        script = os.path.join(self.root, "fake.py")
        with open(script, "w", encoding="utf-8") as f:
            f.write(FAKE_CLI)
        self.shim = os.path.join(self.root, "claude.cmd")
        with open(self.shim, "w") as f:
            f.write(f'@ECHO off\r\n"{sys.executable}" "{script}" %*\r\n')
        for patch in (mock.patch.object(tempfile, "tempdir", self.temp), mock.patch.dict(os.environ)):
            patch.start()
            self.addCleanup(patch.stop)

    def test_the_whole_prompt_arrives(self):
        system = core.summary_prompt("normal", "Spanish") + '\n100% "quoted" & <b> ñ ^'
        self.assertIn("\n", system)
        for content in ("vídeo\nñ", [{"type": "text", "text": "x"}]):
            got = json.loads(core.call_cli(system, content, self.shim, "haiku", core.CancelToken())[0])
            self.assertEqual(got["system"], system)
            self.assertEqual(got["args"][got["args"].index("--tools") + 1], "")
            self.assertNotIn("--system-prompt", got["args"])
        self.assertEqual(os.listdir(self.temp), [])  # the file is gone

    def test_an_exe_works_the_same(self):
        real = subprocess.Popen  # python.exe standing in for claude.exe
        script = os.path.join(self.root, "fake.py")
        with mock.patch.object(core.subprocess, "Popen",
                               side_effect=lambda cmd, **k: real([sys.executable, script] + cmd[1:], **k)):
            got = json.loads(core.call_cli("one\ntwo", "in", "claude.exe", "haiku", core.CancelToken())[0])
        self.assertEqual((got["system"], got["stdin"]), ("one\ntwo", "in"))

    def test_stop_reasons(self):
        os.environ["FAKE_STOP"] = "max_tokens"
        self.assertIsInstance(core.call_cli("s", "c", self.shim, "haiku", core.CancelToken())[0], core.Partial)
        os.environ["FAKE_STOP"] = "refusal"
        with self.assertRaises(core.UserError) as cm, self.assertLogs("shin"):
            core.call_cli("s", "c", self.shim, "haiku", core.CancelToken())
        self.assertEqual(cm.exception.key, "err_ai_refused")

    def test_cancel_ends_the_program_behind_the_shim(self):
        pid_file = os.path.join(self.root, "pid")
        os.environ.update(FAKE="--hang", FAKE_PID=pid_file)
        token, ended = core.CancelToken(), []

        def work():
            try:
                core.call_cli("s", "c", self.shim, "haiku", token)
            except core.Cancelled:
                ended.append(True)

        thread = threading.Thread(target=work)
        thread.start()
        deadline = time.time() + 20
        while time.time() < deadline and not (os.path.exists(pid_file) and os.path.getsize(pid_file)):
            time.sleep(0.05)
        self.assertFalse(core.idle())
        core.cancel_all()  # what closing the window does
        thread.join(10)
        self.assertEqual(ended, [True])
        self.assertTrue(core.idle())
        with open(pid_file) as f:
            pid = f.read()
        tasks = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/NH"], capture_output=True).stdout.decode("ascii", "replace")
        self.assertNotIn("python", tasks.lower())
        self.assertEqual(os.listdir(self.temp), [])

    def test_codex_tools_are_off(self):
        run = mock.Mock(return_value=(0, '{"type":"item.completed","item":{"type":"agent_message","text":"Hi"}}', ""))
        with mock.patch.object(core, "run_child", run):
            self.assertEqual(core.call_codex("s", "c", "codex", "", core.CancelToken())[0], "Hi")
        cmd = run.call_args[0][0]
        self.assertIn("features.shell_tool=false", cmd)
        self.assertIn("web_search=disabled", cmd)
        self.assertEqual(cmd[-1], "-")


class TempFoldersTest(unittest.TestCase):
    def test_only_old_folders_of_shin_are_deleted(self):
        with tempfile.TemporaryDirectory() as base, mock.patch.object(tempfile, "tempdir", base):
            def make(name, mark, age):
                os.mkdir(os.path.join(base, name))
                path = os.path.join(base, name, core.TEMP_MARK if mark else "a.webm")
                open(path, "wb").close()
                os.utime(path, (time.time() - age,) * 2)
            make("shin_old", True, 3 * 24 * 3600)
            make("shin_codex_old", True, 3 * 24 * 3600)
            make("shin_new", True, 60)
            make("shin_other_program", False, 3 * 24 * 3600)
            make("else_old", True, 3 * 24 * 3600)
            with core.temp_folder() as used:
                os.utime(os.path.join(used, core.TEMP_MARK), (0, 0))
                core.clean_old_temps()
                self.assertTrue(os.path.isdir(used))
            self.assertFalse(os.path.exists(used))
            self.assertEqual(sorted(os.listdir(base)), ["else_old", "shin_new", "shin_other_program"])


if __name__ == "__main__":
    unittest.main()
