import unittest
from unittest import mock

from shin import core


class VideoKeyTest(unittest.TestCase):
    def test_link_forms_share_one_key(self):
        for link in ("https://www.youtube.com/watch?v=DbRdlh6UdO8",
                     "https://www.youtube.com/watch?v=DbRdlh6UdO8&t=30s",
                     "https://youtu.be/DbRdlh6UdO8?si=abc",
                     "https://www.youtube.com/shorts/DbRdlh6UdO8",
                     "https://www.youtube.com/embed/DbRdlh6UdO8",
                     "https://www.youtube.com/live/DbRdlh6UdO8"):
            self.assertEqual(core.video_key(link), "DbRdlh6UdO8", link)

    def test_playlist_only(self):
        self.assertTrue(core.is_playlist_only("https://www.youtube.com/playlist?list=PL123"))
        self.assertFalse(core.is_playlist_only("https://www.youtube.com/watch?v=DbRdlh6UdO8&list=PL123"))


class PickTrackTest(unittest.TestCase):
    def fmt(self, url):
        return [{"ext": "vtt", "url": url + ".vtt"}, {"ext": "json3", "url": url}]

    def test_prefers_human_captions(self):
        info = {"language": "es", "subtitles": {"es": self.fmt("human")},
                "automatic_captions": {"es-orig": self.fmt("auto")}}
        self.assertEqual(core.pick_track(info), "human")

    def test_prefers_original_auto_track(self):
        info = {"language": "es", "automatic_captions": {"en": self.fmt("en"), "es-orig": self.fmt("orig"),
                                                          "es": self.fmt("es")}}
        self.assertEqual(core.pick_track(info), "orig")

    def test_ignores_live_chat_and_handles_none(self):
        self.assertIsNone(core.pick_track({"subtitles": {"live_chat": self.fmt("chat")}}))
        self.assertIsNone(core.pick_track({}))


class TextTest(unittest.TestCase):
    def test_json3_text_joins_and_collapses_spaces(self):
        data = {"events": [{"segs": [{"utf8": "Hola "}, {"utf8": "mundo"}]}, {"tStartMs": 1},
                           {"segs": [{"utf8": "\n¿qué  tal?"}]}]}
        self.assertEqual(core.json3_text(data), "Hola mundo ¿qué tal?")

    def test_friendly_errors(self):
        cases = {"ERROR: [youtube] x: Private video. Sign in": "err_private",
                 "Sign in to confirm your age": "err_age",
                 "Join this channel to get access to members-only content": "err_members",
                 "Video unavailable": "err_unavailable",
                 "ERROR: [youtube] aaaaaaaaaaa: This video is unavailable": "err_unavailable",
                 "Unable to download webpage: <urlopen error [Errno 11001] getaddrinfo failed>": "err_network",
                 "something new and strange": "err_youtube"}
        for message, key in cases.items():
            self.assertEqual(core.friendly_error(Exception(message)).key, key, message)

    def test_parse_version(self):
        self.assertGreater(core.parse_version("v2.0.1"), core.parse_version("2.0.0"))
        self.assertEqual(core.parse_version("v1.10.0"), (1, 10, 0))


class PromptTest(unittest.TestCase):
    def test_output_language(self):
        self.assertEqual(core.output_language("app", "es"), "Spanish")
        self.assertEqual(core.output_language("app", "en"), "English")
        self.assertEqual(core.output_language("fr", "es"), "French")
        self.assertIsNone(core.output_language("video", "es"))

    def test_prompts_mention_language_and_length(self):
        self.assertIn("Write in Spanish", core.summary_prompt("short", "Spanish"))
        self.assertIn("same language as the transcript", core.summary_prompt("normal", None))
        self.assertNotEqual(core.summary_prompt("short", "English"), core.summary_prompt("detailed", "English"))

    def test_savings_estimate(self):
        self.assertEqual(core.estimated_savings("cli"), core.CLEAN_SESSION_OVERHEAD - core.LEAN_OVERHEAD["cli"])
        self.assertEqual(core.estimated_savings("api"), core.CLEAN_SESSION_OVERHEAD)


class SummarizeTest(unittest.TestCase):
    cfg = {"summary_lang": "app", "ui_lang": "es", "backend": "api", "model": "haiku", "api_key": "x"}

    def test_short_transcript_is_one_call(self):
        with mock.patch.object(core, "call_claude", return_value=("ok", 10)) as call:
            text, tokens = core.summarize({"title": "T"}, "word " * 100, self.cfg, "normal",
                                          core.CancelToken(), lambda *a, **k: None)
        self.assertEqual((text, tokens, call.call_count), ("ok", 10, 1))

    def test_long_transcript_is_split_and_combined(self):
        long_text = "x" * (core.CHUNK_CHARS * 2 + 10)
        with mock.patch.object(core, "call_claude", return_value=("part", 5)) as call:
            _, tokens = core.summarize({"title": "T"}, long_text, self.cfg, "normal",
                                       core.CancelToken(), lambda *a, **k: None)
        self.assertEqual(call.call_count, 4)  # three parts and the final combination
        self.assertEqual(tokens, 20)

    def test_cancel_token(self):
        token = core.CancelToken()
        token.check()
        token.cancel()
        with self.assertRaises(core.Cancelled):
            token.check()


class VisualTest(unittest.TestCase):
    def test_json3_segments_and_timed_lines(self):
        data = {"events": [{"tStartMs": 0, "segs": [{"utf8": "Hola"}]}, {"tStartMs": 5000, "segs": [{"utf8": "\n"}]},
                           {"tStartMs": 12000, "segs": [{"utf8": "mundo"}]},
                           {"tStartMs": 65000, "segs": [{"utf8": "adiós"}]}]}
        segs = core.json3_segments(data)
        self.assertEqual(segs, [(0, "Hola"), (12, "mundo"), (65, "adiós")])
        self.assertEqual(core.timed_lines(segs), [(0, "[0:00] Hola mundo"), (65, "[1:05] adiós")])
        self.assertEqual(core.fmt_time(3725), "1:02:05")

    def test_speech_is_sparse(self):
        self.assertTrue(core.speech_is_sparse("", 300))
        self.assertTrue(core.speech_is_sparse("la la la " * 10, 600))  # 30 words in 10 minutes
        self.assertFalse(core.speech_is_sparse("word " * 1300, 600))  # 130 words a minute
        self.assertFalse(core.speech_is_sparse("word " * 50, None))  # unknown duration: only empty is sparse

    def test_frame_budget(self):
        self.assertEqual(core.frame_budget(30), core.MIN_FRAMES)
        self.assertEqual(core.frame_budget(600), 41)
        self.assertEqual(core.frame_budget(7200), core.MAX_FRAMES)

    def test_pick_frame_times_covers_video_and_prefers_scene_changes(self):
        import numpy as np
        flat = lambda v: np.full((18, 32), v, dtype=np.float32)
        # 0-49 s one shot, a cut at 50 s, then another shot
        keys = [(t, flat(0 if t < 50 else 200)) for t in range(0, 100, 2)]
        picked = core.pick_frame_times(keys, 2, 100)
        self.assertEqual(picked, [0, 50])
        self.assertEqual(len(core.pick_frame_times(keys, 10, 100)), 10)
        self.assertEqual(core.pick_frame_times(keys[:3], 10, 100), [0, 2, 4])

    def test_visual_blocks_interleave_frames_by_time(self):
        blocks = core.visual_blocks("a b", [(0, "a"), (30, "b")], [(15, b"JPG")])
        kinds = [b["type"] for b in blocks]
        self.assertEqual(kinds, ["text", "image", "text"])
        self.assertIn("[0:00] a", blocks[0]["text"])
        self.assertTrue(blocks[0]["text"].endswith("[Frame at 0:15]"))
        self.assertEqual(blocks[1]["source"]["media_type"], "image/jpeg")
        self.assertIn("[0:30] b", blocks[2]["text"])
        silent = core.visual_blocks("", [], [(0, b"JPG")])
        self.assertIn("no speech", silent[0]["text"])

    def test_split_blocks(self):
        blocks = [{"type": "text", "text": "x" * 6}, {"type": "image"}, {"type": "text", "text": "y" * 6}]
        parts = core.split_blocks(blocks, limit=10)
        self.assertEqual([[b["type"] for b in p] for p in parts], [["text", "image"], ["text"]])
        self.assertEqual(len(core.split_blocks([{"type": "text", "text": "z" * 25}], limit=10)), 3)

    def test_visual_hint_marker(self):
        self.assertIn(core.NEEDS_VISUAL, core.summary_prompt("normal", "Spanish"))
        self.assertNotIn(core.NEEDS_VISUAL, core.summary_prompt("normal", "Spanish", visual=True))
        self.assertEqual(core.split_visual_hint(core.NEEDS_VISUAL + "\nResumen"), ("Resumen", True))
        self.assertEqual(core.split_visual_hint("Resumen"), ("Resumen", False))

    def test_summarize_visual_sends_frames_in_one_call(self):
        cfg = {"summary_lang": "app", "ui_lang": "es", "backend": "cli", "model": "haiku"}
        with mock.patch.object(core, "call_claude", return_value=("ok", 10)) as call:
            core.summarize({"title": "T"}, "", cfg, "normal", core.CancelToken(), lambda *a, **k: None,
                           frames=[(0, b"A"), (5, b"B")], segments=[])
        system, content = call.call_args[0][:2]
        self.assertIn("frames", system)
        self.assertEqual(sum(b["type"] == "image" for b in content), 2)
        self.assertEqual(content[0]["text"], core.TASK_SUMMARY)
        self.assertIn("Title: T", content[1]["text"])

    def test_cli_sends_blocks_as_stream_json(self):
        proc = mock.Mock(returncode=0)
        proc.communicate.return_value = (b'{"type":"system"}\n{"type":"result","result":"Hi","usage":'
                                         b'{"input_tokens":5,"output_tokens":2}}\n', b"")
        with mock.patch.object(core.subprocess, "Popen", return_value=proc) as popen:
            text, tokens = core.call_cli("sys", [{"type": "text", "text": "x"}], "claude", "haiku",
                                         core.CancelToken())
        self.assertEqual((text, tokens), ("Hi", 7))
        cmd = popen.call_args[0][0]
        self.assertIn("stream-json", cmd)
        env = popen.call_args[1]["env"]  # the user's CLAUDE.md and memory are not sent with a video
        self.assertEqual(env["CLAUDE_CODE_DISABLE_CLAUDE_MDS"], "1")
        sent = core.json.loads(proc.communicate.call_args[0][0])
        self.assertEqual(sent["message"]["content"], [{"type": "text", "text": "x"}])


class DownloadTest(unittest.TestCase):
    def test_bundled_deno_comes_first(self):
        with mock.patch.object(core, "bundled_deno", return_value="C:/app/bin/deno.exe"), \
                mock.patch.object(core.shutil, "which", side_effect={"deno": "C:/x/deno.exe", "node": "n"}.get):
            self.assertEqual(core.js_runtimes(), {"deno": {"path": "C:/app/bin/deno.exe"}, "node": {"path": "n"}})

    def test_bundled_deno_in_the_frozen_app(self):
        import tempfile
        with tempfile.TemporaryDirectory() as base:
            os_path = core.os.path.join(base, "bin", "deno.exe" if core.IS_WIN else "deno")
            core.os.makedirs(core.os.path.dirname(os_path))
            open(os_path, "wb").close()
            with mock.patch.object(core.sys, "_MEIPASS", base, create=True):
                self.assertEqual(core.bundled_deno(), os_path)

    def test_js_runtimes_found_on_path(self):
        paths = {"node": "C:/node/node.exe"}
        with mock.patch.object(core, "bundled_deno", return_value=None), \
                mock.patch.object(core.shutil, "which", side_effect=paths.get):
            self.assertEqual(core.js_runtimes(), {"node": {"path": "C:/node/node.exe"}})
            self.assertEqual(core.ydl_opts(format="x")["js_runtimes"], {"node": {"path": "C:/node/node.exe"}})
        with mock.patch.object(core, "bundled_deno", return_value=None), \
                mock.patch.object(core.shutil, "which", return_value=None):
            self.assertNotIn("js_runtimes", core.ydl_opts())

    def test_refused_formats_are_skipped(self):
        import tempfile
        from yt_dlp.utils import DownloadError
        tried = []

        class FakeYDL:
            def __init__(self, opts):
                self.opts = opts

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def download(self, links):
                tried.append(self.opts["format"])
                if len(tried) == 1:
                    raise DownloadError("ERROR: unable to download video data: HTTP Error 403: Forbidden")
                open(self.opts["outtmpl"].replace("%(ext)s", "webm"), "wb").close()

        with tempfile.TemporaryDirectory() as tmp, mock.patch("yt_dlp.YoutubeDL", FakeYDL):
            path = core.download_media("link", tmp, "a", ("f1", "f2", "f3"), core.CancelToken())
            self.assertTrue(path.endswith("a.webm"))
        self.assertEqual(tried, ["f1", "f2"])


class GpuTest(unittest.TestCase):
    def setUp(self):
        self.ct2 = mock.Mock(get_cuda_device_count=mock.Mock(return_value=1))
        mock.patch.dict("sys.modules", {"ctranslate2": self.ct2}).start()
        mock.patch.object(core, "_gpu_failed", False).start()
        mock.patch.object(core, "CUDA_LIBS", ("cublas64_12.dll", "cudnn64_9.dll")).start()
        self.addCleanup(mock.patch.stopall)

    def test_gpu_needs_cuda_libraries(self):
        with mock.patch.object(core, "_can_load", return_value=True):
            self.assertTrue(core.cuda_available())
        with mock.patch.object(core, "_can_load", side_effect=lambda n: n != "cublas64_12.dll"):
            self.assertFalse(core.cuda_available())

    def test_no_gpu_retry_after_a_failure(self):
        core._gpu_failed = True
        with mock.patch.object(core, "_can_load", return_value=True):
            self.assertFalse(core.cuda_available())


class CliAuthTest(unittest.TestCase):
    def status(self, out):
        return mock.patch.object(core.subprocess, "run", return_value=mock.Mock(stdout=out))

    def test_auth_status(self):
        with self.status(b'{"loggedIn": true, "email": "a@b.c"}'):
            self.assertTrue(core.cli_logged_in("claude"))
        with self.status(b'{"loggedIn": false, "authMethod": "none"}'):
            self.assertIs(core.cli_logged_in("claude"), False)
        with self.status(b"error: unknown command 'auth'"):  # older Claude Code: unknown, just try
            self.assertIsNone(core.cli_logged_in("claude"))
        with mock.patch.object(core.subprocess, "run", side_effect=OSError):
            self.assertIsNone(core.cli_logged_in("claude"))

    def login(self, alive=True):
        login = core.CliLogin("claude")
        login.proc = mock.Mock()
        login.proc.poll.return_value = None if alive else 1
        return login

    def test_login_wait_returns_once_signed_in(self):
        login = self.login()
        token = core.CancelToken()
        with mock.patch.object(token.event, "wait", return_value=False), \
                mock.patch.object(core, "cli_logged_in", side_effect=[False, False, True]):
            self.assertTrue(login.wait(token))
        login.proc.kill.assert_called()

    def test_login_wait_fails_when_login_exits_signed_out(self):
        login = self.login(alive=False)
        token = core.CancelToken()
        with mock.patch.object(token.event, "wait", return_value=False), \
                mock.patch.object(core, "cli_logged_in", return_value=False):
            self.assertFalse(login.wait(token))

    def test_login_wait_cancel(self):
        login = self.login()
        token = core.CancelToken()
        token.cancel()
        with self.assertRaises(core.Cancelled):
            login.wait(token)

    def test_login_picks_up_sign_in_url(self):
        login = core.CliLogin("claude")
        login.proc = mock.Mock(stdout=[b"Opening browser...\n",
                                       b"If it did not open: https://claude.ai/oauth/authorize?x=1&y=2\n"])
        login._read()
        self.assertEqual(login.url, "https://claude.ai/oauth/authorize?x=1&y=2")


class YtdlpUpdateTest(unittest.TestCase):
    def setUp(self):
        import tempfile
        self.dir = tempfile.mkdtemp()
        self.patches = [mock.patch.object(core, "ytdlp_dir", return_value=self.dir),
                        mock.patch.object(core, "bundled_version", return_value="2026.1.1")]
        for p in self.patches:
            p.start()
        self.path_before = list(core.sys.path)

    def tearDown(self):
        for p in self.patches:
            p.stop()
        core.sys.path[:] = self.path_before
        __import__("shutil").rmtree(self.dir, ignore_errors=True)

    def fake_pypi(self, versions):
        def wheel(dist):
            v = versions[dist]
            name = dist.replace("-", "_") + f"-{v}-py3-none-any.whl"
            return v, {"filename": name, "url": "https://x/" + name, "digests": {"sha256": "ab" * 32}}
        return mock.patch.object(core, "_pypi_wheel", side_effect=wheel)

    def fake_download(self):
        def write(url, path, sha):
            open(path, "wb").close()
        return mock.patch.object(core, "_download_checked", side_effect=write)

    def test_downloads_newer_and_activates_it(self):
        with self.fake_pypi({"yt-dlp": "2026.2.2", "yt-dlp-ejs": "2026.1.1"}), self.fake_download() as dl:
            self.assertEqual(core.update_ytdlp(force=True), "2026.2.2")
        self.assertEqual(dl.call_count, 1)  # ejs is not newer than the bundled one
        with mock.patch.dict(core.sys.modules, {"yt_dlp": None}):
            del core.sys.modules["yt_dlp"]
            self.assertEqual(core.activate_ytdlp(), "2026.2.2")
        self.assertTrue(core.sys.path[0].endswith("yt_dlp-2026.2.2-py3-none-any.whl"))

    def test_checks_once_a_day(self):
        with self.fake_pypi({"yt-dlp": "2026.1.1", "yt-dlp-ejs": "2026.1.1"}) as pypi, self.fake_download():
            core.update_ytdlp()
            core.update_ytdlp()
        self.assertEqual(pypi.call_count, 2)  # one call per package, only on the first run

    def test_never_raises(self):
        with mock.patch.object(core, "_pypi_wheel", side_effect=OSError("offline")):
            self.assertIsNone(core.update_ytdlp(force=True))

    def test_ignores_wheels_older_than_bundled(self):
        core._save_ytdlp_state({"yt-dlp": {"version": "2025.1.1", "file": "old.whl"}})
        open(__import__("os").path.join(self.dir, "old.whl"), "wb").close()
        self.assertEqual(core.activate_ytdlp(), "2026.1.1")
        self.assertEqual(core.sys.path, self.path_before)


class ProvidersTest(unittest.TestCase):
    def cfg(self, **kw):
        base = {"backend": "openai", "keys": {"openai": "k"}, "models": {}, "base_url": "", "model": "haiku",
                "summary_lang": "app", "ui_lang": "en"}
        base.update(kw)
        return base

    def tearDown(self):
        core._auto_models.clear()

    def test_pick_model_prefers_the_newest_small_stable_model(self):
        ids = ["gpt-5", "gpt-5-mini", "gpt-5.4-mini", "gpt-5.4-mini-2026-03-01", "text-embedding-3-small",
               "gpt-5.4-mini-tts", "gpt-6-preview-mini"]
        self.assertEqual(core.pick_model(ids), "gpt-5.4-mini")
        self.assertEqual(core.pick_model(["gemini-3.5-flash-lite", "gemini-3.5-flash", "gemini-3.5-pro"]),
                         "gemini-3.5-flash")
        self.assertEqual(core.pick_model(["llama3.2:latest"]), "llama3.2:latest")
        self.assertEqual(core.pick_model([]), "")

    def test_missing_setup(self):
        self.assertIsNone(core.missing_setup(self.cfg()))
        self.assertEqual(core.missing_setup(self.cfg(keys={}))[0], "err_ai_no_key")
        self.assertIsNone(core.missing_setup(self.cfg(backend="ollama", keys={})))
        self.assertEqual(core.missing_setup(self.cfg(backend="custom"))[0], "err_no_url")
        self.assertIsNone(core.missing_setup(self.cfg(backend="custom", base_url="http://localhost:8000/v1")))
        with mock.patch.object(core, "find_codex", return_value=None):
            self.assertEqual(core.missing_setup(self.cfg(backend="codex"))[0], "err_no_codex")

    def test_savings_only_for_claude(self):
        self.assertEqual(core.estimated_savings("openai"), 0)
        self.assertEqual(core.estimated_savings("codex"), 0)

    def test_frames_become_openai_image_parts(self):
        blocks = [{"type": "text", "text": "hi"},
                  {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": "QUJD"}}]
        self.assertEqual(core._openai_content(blocks),
                         [{"type": "text", "text": "hi"},
                          {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64,QUJD"}}])

    def test_call_openai_chooses_a_model_and_counts_tokens(self):
        calls = []

        def fake(cfg, path, body=None, timeout=600):
            calls.append((path, body))
            if path == "/models":
                return {"data": [{"id": "models/gemini-3.5-flash"}, {"id": "models/gemini-3.5-pro"}]}
            return {"choices": [{"message": {"content": "<think>x</think> Summary"}}],
                    "usage": {"prompt_tokens": 100, "completion_tokens": 20}}

        with mock.patch.object(core, "_openai_request", side_effect=fake):
            text, used = core.call_ai("sys", "content", self.cfg(backend="gemini", keys={"gemini": "k"}),
                                      core.CancelToken())
        self.assertEqual((text, used), ("Summary", 120))
        self.assertEqual(calls[1][1]["model"], "gemini-3.5-flash")
        self.assertEqual(calls[1][1]["messages"][0], {"role": "system", "content": "sys"})

    def test_bad_model_name_is_refused(self):
        with self.assertRaises(core.UserError):
            core.resolve_model(self.cfg(models={"openai": "gpt; rm -rf"}))

    def test_parse_codex_output(self):
        out = "\n".join([
            '{"type":"thread.started"}',
            '{"type":"item.completed","item":{"type":"error","message":"minor","severity":"warning"}}',
            '{"type":"item.completed","item":{"type":"agent_message","text":" Paris. "}}',
            '{"type":"turn.completed","usage":{"input_tokens":12000,"output_tokens":5}}'])
        self.assertEqual(core.parse_codex_output(out), ("Paris.", 12005, ""))
        failed = '{"type":"turn.failed","error":{"message":"401 Unauthorized"}}'
        self.assertEqual(core.parse_codex_output(failed)[2], "401 Unauthorized")


class UpdateTest(unittest.TestCase):
    PAYLOAD = b"fake installer " * 1000

    def release(self, tag="v99.0.0", assets=None):
        return {"tag_name": tag, "html_url": "https://github.com/x/y/releases/tag/" + tag,
                "assets": assets if assets is not None else [
                    {"name": "notes.txt", "browser_download_url": "https://x/notes.txt"},
                    {"name": "ShinSetup.exe", "browser_download_url": "https://x/setup.exe",
                     "size": len(self.PAYLOAD),
                     "digest": "sha256:" + __import__("hashlib").sha256(self.PAYLOAD).hexdigest()}]}

    def test_parse_release_picks_installer(self):
        up = core.parse_release(self.release())
        self.assertEqual(up["version"], "99.0.0")
        self.assertEqual(up["asset_url"], "https://x/setup.exe")
        self.assertEqual(len(up["sha256"]), 64)

    def test_parse_release_ignores_older_and_missing_installer(self):
        self.assertIsNone(core.parse_release(self.release(tag="v0.0.1")))
        self.assertIsNone(core.parse_release(self.release(assets=[]))["asset_url"])

    def fake_urlopen(self, data):
        resp = mock.MagicMock()
        resp.__enter__.return_value = resp
        chunks = [data[i:i + 4096] for i in range(0, len(data), 4096)] + [b""]
        resp.read.side_effect = lambda n=-1: chunks.pop(0)
        resp.headers = {}
        return mock.patch.object(core.urllib.request, "urlopen", return_value=resp)

    def test_download_checks_hash(self):
        up = core.parse_release(self.release())
        seen = []
        with self.fake_urlopen(self.PAYLOAD):
            path = core.download_update(up, seen.append, core.CancelToken())
        try:
            with open(path, "rb") as f:
                self.assertEqual(f.read(), self.PAYLOAD)
            self.assertTrue(seen)
        finally:
            __import__("shutil").rmtree(__import__("os").path.dirname(path), ignore_errors=True)

    def test_download_rejects_tampered_file(self):
        up = core.parse_release(self.release())
        tampered = b"X" + self.PAYLOAD[1:]
        with self.fake_urlopen(tampered), self.assertRaises(core.UserError) as cm:
            core.download_update(up, lambda p: None, core.CancelToken())
        self.assertEqual(cm.exception.key, "err_update_download")

    def test_only_installed_windows_app_updates_itself(self):
        with mock.patch.object(core.sys, "frozen", True, create=True), mock.patch.object(core, "IS_WIN", True):
            self.assertTrue(core.can_self_update())
        with mock.patch.object(core, "IS_WIN", False):
            self.assertFalse(core.can_self_update())


if __name__ == "__main__":
    unittest.main()
