import unittest
from unittest import mock

from destil import core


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
        self.assertEqual(core.estimated_savings("cli"), core.CLEAN_SESSION_OVERHEAD - 1_400)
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


if __name__ == "__main__":
    unittest.main()
