import glob
import os
import re
import sys
import tempfile
import unittest
from unittest import mock

from shin import core, storage
from shin.i18n import STRINGS

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class StorageTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.patch = mock.patch.object(storage, "data_dir", return_value=self.tmp.name)
        self.patch.start()

    def tearDown(self):
        self.patch.stop()
        self.tmp.cleanup()

    def test_history_upsert_keeps_newest_first_and_unique(self):
        storage.upsert_history({"key": "a", "title": "A"})
        storage.upsert_history({"key": "b", "title": "B"})
        storage.upsert_history({"key": "a", "title": "A2"})
        self.assertEqual([(i["key"], i["title"]) for i in storage.load_history()], [("a", "A2"), ("b", "B")])

    def test_history_is_capped(self):
        storage.save_history([{"key": str(i)} for i in range(storage.HISTORY_MAX + 20)])
        self.assertEqual(len(storage.load_history()), storage.HISTORY_MAX)

    def test_config_round_trip_and_legacy_model_labels(self):
        cfg = storage.load_config()
        self.assertEqual(cfg["backend"], "cli")
        cfg.update(model="Sonnet (equilibrado)", api_key="secret-value")
        storage.save_config(cfg)
        with open(storage.config_file(), encoding="utf-8") as f:
            self.assertNotIn("secret-value", f.read())  # never stored in clear text
        again = storage.load_config()
        self.assertEqual((again["model"], again["api_key"]), ("sonnet", "secret-value"))

    def test_provider_keys_are_stored_encrypted(self):
        cfg = storage.load_config()
        self.assertEqual((cfg["keys"], cfg["models"]), ({}, {}))
        cfg.update(backend="openai", keys={"openai": "sk-openai-value", "gemini": ""}, models={"openai": "m"})
        storage.save_config(cfg)
        with open(storage.config_file(), encoding="utf-8") as f:
            self.assertNotIn("sk-openai-value", f.read())
        again = storage.load_config()
        self.assertEqual((again["keys"], again["models"]), ({"openai": "sk-openai-value"}, {"openai": "m"}))

    @unittest.skipUnless(sys.platform == "win32", "DPAPI is Windows-only")
    def test_dpapi_round_trip(self):
        self.assertEqual(storage.read_secret(storage.store_secret("abc")), "abc")


class I18nTest(unittest.TestCase):
    def test_languages_have_the_same_keys(self):
        self.assertEqual(set(STRINGS["es"]), set(STRINGS["en"]))

    def test_every_used_key_exists(self):
        source = ""
        for path in glob.glob(os.path.join(ROOT, "shin", "*.py")):
            with open(path, encoding="utf-8") as f:
                source += f.read()
        used = {k for k in re.findall(r"""\bt\(\s*["']([a-z_]+)["']""", source) if not k.endswith("_")}
        used |= set(re.findall(r"""["']((?:err|st|sc)_[a-z_]+)["']""", source))
        used |= {"length_" + k for k in core.LENGTHS} | {"model_" + k for k in core.MODELS}
        used |= {"lang_" + k for k in list(core.LANGUAGE_NAMES) + ["app", "video"]}
        self.assertEqual(used - set(STRINGS["es"]), set())


class UiImportTest(unittest.TestCase):
    """The interface module must import in both themes (a broken palette stops the app at launch)."""

    def test_imports_in_light_and_dark(self):
        import importlib
        for theme in ("light", "dark"):
            with mock.patch.dict(os.environ, {"SHIN_THEME": theme}):
                sys.modules.pop("shin.ui", None)
                ui = importlib.import_module("shin.ui")
                self.assertEqual(ui.LIGHT, theme == "light")
                for name in ("BG", "FG", "ERROR", "SUCCESS", "SCROLL", "SCROLL_ACTIVE", "PLACEHOLDER"):
                    self.assertRegex(getattr(ui, name), r"^#[0-9a-f]{6}$")


if __name__ == "__main__":
    unittest.main()
