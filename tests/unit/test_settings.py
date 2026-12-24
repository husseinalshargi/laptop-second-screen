"""The settings that people edit by hand, the files that must stay private, and what a service says about itself."""
import os
import socket
import stat
import tempfile
import unittest
from unittest import mock

from laptop_second_screen import files, settings, status
from laptop_second_screen.laptops import Laptop, all_laptops, new_laptop


class SettingsTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = folder.name
        patch = mock.patch.multiple(files, CONFIG=self.folder, STATE=f"{self.folder}/state")
        patch.start()
        self.addCleanup(patch.stop)

    def write(self, name, text):
        files.write_private(f"{self.folder}/laptop-1/{name}", text)

    def test_without_a_file_the_defaults_count(self):
        self.assertEqual(Laptop(1).settings(), settings.DEFAULTS)

    def test_a_setting_replaces_its_default(self):
        self.write("settings.json", '{"role": "main", "side": "left"}')
        self.assertEqual(Laptop(1).settings(), {"role": "main", "name": "", "side": "left", "max_mbit": 25})
        Laptop(1).save(name="kitchen")
        self.assertEqual(Laptop(1).settings(), {"role": "main", "name": "kitchen", "side": "left", "max_mbit": 25})

    def test_mistakes_are_explained(self):
        for text in ("{", "[]", "5", '{"side": "top"}', '{"max_mbit": 0}', '{"max_mbit": true}', '{"max_mbit": "25"}',
                     '{"sid": "left"}', '{"name": 5}'):
            self.write("settings.json", text)
            with self.subTest(text):
                self.assertRaisesRegex(settings.SetupProblem, "settings.json", Laptop(1).settings)
                self.assertEqual(Laptop(1).role(), "")

    def test_a_missing_or_damaged_key_counts_as_not_paired(self):
        for text in (None, "", "abcd", "not a key"):
            if text is not None:
                self.write("secret", text)
            with self.subTest(text):
                self.assertIsNone(Laptop(1).key())
                self.assertEqual(all_laptops(), [])
        self.write("secret", "ab" * 32 + "\n")
        self.assertEqual(Laptop(1).key(), b"\xab" * 32)

    def test_a_new_laptop_gets_the_first_free_number(self):
        for number in (1, 2, 3):
            new_laptop().save_key(b"k" * 32)
            self.assertEqual([laptop.number for laptop in all_laptops()], list(range(1, number + 1)))
        Laptop(2).delete()
        self.assertEqual(new_laptop().number, 2)

    def test_a_strange_name_does_not_break_the_settings(self):
        for name in (None, "", 5, ["kitchen"], "x" * 1000):
            with self.subTest(name):
                Laptop(1).meet(name)
                self.assertLessEqual(len(Laptop(1).settings()["name"]), 60)
                self.assertTrue(Laptop(1).settings()["name"])

    def test_only_the_user_can_read_the_files(self):
        Laptop(1).save_key(b"k" * 32)
        Laptop(1).remember("permission", "text")
        self.assertEqual(Laptop(1).recall("permission"), "text")
        for path in (f"{self.folder}/laptop-1/secret", f"{self.folder}/state/laptop-1/permission"):
            self.assertEqual(stat.S_IMODE(os.stat(path).st_mode), 0o600)
            self.assertEqual(stat.S_IMODE(os.stat(os.path.dirname(path)).st_mode), 0o700)


class StatusTest(unittest.TestCase):
    """The service tells systemd what it does, and the window reads it there."""

    def test_what_the_service_tells_arrives(self):
        with tempfile.TemporaryDirectory() as folder:
            for name in (f"{folder}/notify", f"@test-{os.getpid()}"):
                with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as systemd, \
                     mock.patch.dict(os.environ, NOTIFY_SOCKET=name):
                    systemd.bind(name.replace("@", "\0"))
                    status.tell(status.ON, "1920 x 1080")
                    self.assertEqual(systemd.recv(99), b"STATUS=on: 1920 x 1080")
        with mock.patch.dict(os.environ):
            os.environ.pop("NOTIFY_SOCKET", None)
            status.tell(status.ON)

    def test_what_the_window_reads(self):
        laptop = mock.Mock(service="app.service", recall=lambda name: "no encoder", is_on=lambda: True)
        for state, text, expected in (("active", "on: 1920 x 1080", ("on", "1920 x 1080")),
                                      ("active", "waiting: ", ("waiting", "")), ("active", "", ("waiting", "starting")),
                                      ("activating", "problem: it broke", ("problem", "it broke")),
                                      ("activating", "on: before the crash", ("waiting", "starting")),
                                      ("inactive", "on: old news", ("waiting", "starting")),
                                      ("failed", "", ("problem", "no encoder"))):
            answer = mock.Mock(stdout=f"ActiveState={state}\nStatusText={text}\n")
            with self.subTest(state), mock.patch("subprocess.run", return_value=answer):
                self.assertEqual(status.read(laptop), expected)

        # Off is off, whatever its service still does
        laptop.is_on = lambda: False
        for state in ("active", "deactivating", "failed", "inactive"):
            with mock.patch("subprocess.run", return_value=mock.Mock(stdout=f"ActiveState={state}\nStatusText=on: ")):
                self.assertEqual((status.read(laptop), status.runs(laptop)), (("off", ""), False))


if __name__ == "__main__":
    unittest.main()
