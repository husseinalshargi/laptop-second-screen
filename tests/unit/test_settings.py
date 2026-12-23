"""The settings that people edit by hand, and the files that must stay private."""
import os
import stat
import tempfile
import unittest
from unittest import mock

from laptop_second_screen import files, settings


class SettingsTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = folder.name
        for patch in (mock.patch.object(settings, "PATH", f"{self.folder}/settings.json"),
                      mock.patch.multiple(files, CONFIG=self.folder, STATE=f"{self.folder}/state")):
            patch.start()
            self.addCleanup(patch.stop)

    def write(self, name, text):
        files.write_private(f"{self.folder}/{name}", text)

    def test_without_a_file_the_defaults_count(self):
        self.assertEqual(settings.load(), settings.DEFAULTS)

    def test_a_setting_replaces_its_default(self):
        self.write("settings.json", '{"role": "main", "side": "left"}')
        self.assertEqual(settings.load(), {"role": "main", "side": "left", "max_mbit": 25})

    def test_mistakes_are_explained(self):
        for text in ("{", "[]", "5", '{"side": "top"}', '{"max_mbit": 0}', '{"max_mbit": true}', '{"max_mbit": "25"}',
                     '{"sid": "left"}'):
            self.write("settings.json", text)
            with self.subTest(text), self.assertRaisesRegex(settings.SetupProblem, "settings.json"):
                settings.load()

    def test_a_missing_or_damaged_key_counts_as_not_paired(self):
        self.assertIsNone(files.load_key())
        for text in ("", "abcd", "not a key"):
            self.write("secret", text)
            with self.subTest(text):
                self.assertIsNone(files.load_key())
        self.write("secret", "ab" * 32 + "\n")
        self.assertEqual(files.load_key(), b"\xab" * 32)

    def test_only_the_user_can_read_the_files(self):
        files.remember("permission", "text")
        self.assertEqual(files.recall("permission"), "text")
        self.assertEqual(stat.S_IMODE(os.stat(f"{files.STATE}/permission").st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(os.stat(files.STATE).st_mode), 0o700)
        self.assertEqual(os.listdir(files.STATE), ["permission"])


if __name__ == "__main__":
    unittest.main()
