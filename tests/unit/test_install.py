"""Installing and removing, with stand-ins for everything that would change this computer."""
import os
import tempfile
import unittest
from unittest import mock

from gi.repository import GLib

from laptop_second_screen import APP_ID, app, files, settings
from laptop_second_screen.kde import changes
from laptop_second_screen.setup import install, packages


class InstallTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder, self.ran, self.kde = folder.name, [], {}
        folders = {"CONFIG": f"{self.folder}/config", "STATE": f"{self.folder}/state"}
        for patch in (mock.patch.multiple(files, **folders), mock.patch.multiple(install, **folders),
                      mock.patch.object(settings, "PATH", f"{self.folder}/config/settings.json"),
                      mock.patch.object(install, "FILES", {name: f"{self.folder}/{name}" for name in install.FILES}),
                      mock.patch.object(install, "_run", lambda *command: self.ran.append(command)),
                      mock.patch.object(install, "_own_path", lambda: "/home/someone/My Apps/app.AppImage"),
                      mock.patch.object(install, "kde_version", lambda: (6, 8)),
                      mock.patch.multiple(packages, prepare=lambda: None, check=lambda: None),
                      mock.patch.dict(os.environ, XDG_SESSION_TYPE="wayland"),
                      mock.patch.multiple(changes, _read=self.read_kde, _write=self.write_kde,
                                          kde_version=lambda: (6, 8), _reload_kwin=lambda command: None,
                                          _desktop_ids=lambda: ["one"], _create_desktop=lambda: None)):
            patch.start()
            self.addCleanup(patch.stop)

    def read_kde(self, *place):
        return self.kde.get(place, "")

    def write_kde(self, file, group, key, value):
        self.kde[file, group, key] = value
        if value == "--delete":
            del self.kde[file, group, key]

    def read(self, name):
        with open(f"{self.folder}/{name}", encoding="utf-8") as file:
            return file.read()

    def test_the_service_and_the_menu_entry_start_this_app(self):
        install.install("main")
        self.assertIn('ExecStart="/home/someone/My Apps/app.AppImage" run\n', self.read("app.service"))
        self.assertIn('Exec="/home/someone/My Apps/app.AppImage" toggle\n', self.read("app.desktop"))
        self.assertIn(f"Icon={APP_ID}\n", self.read("app.desktop"))
        self.assertEqual(self.ran[-1], ("systemctl", "--user", "restart", install.SERVICE))

    def test_remove_leaves_nothing_behind_not_even_the_key(self):
        for role in ("main", "second"):
            with self.subTest(role):
                files.write_private(f"{self.folder}/config/secret", "key")
                install.install(role)
                install.install(role)
                self.assertTrue(self.kde)
                install.remove()
                self.assertEqual(os.listdir(self.folder), [])
                self.assertEqual(self.kde, {})

    def test_remove_brings_the_users_own_values_back(self):
        own = {("kwinrc", "Effect-hidecursor", "InactivityDuration"): "30"}
        self.kde = dict(own)
        install.install("second")
        self.assertNotEqual(self.kde, own)
        install.remove()
        self.assertEqual(self.kde, own)

    def test_another_role_takes_the_old_one_back_first(self):
        install.install("second")
        install.install("main")
        self.assertEqual(set(self.kde), {place[:3] for place in changes.ON_MAIN_LAPTOP})

    def test_remove_works_with_broken_settings(self):
        install.install("main")
        files.write_private(settings.PATH, "{ broken")
        app._do(["remove"])
        self.assertEqual(os.listdir(self.folder), [])

    def set_up(self, words, *answers):
        """Runs the setup like in a terminal, and returns everything that it shows."""
        shown = []
        with mock.patch("builtins.print", shown.append), mock.patch("builtins.input", mock.Mock(side_effect=answers)):
            app._do(words)
        return "\n".join(shown)

    def test_a_new_laptop_is_asked_which_one_it_is(self):
        code = self.set_up(["install"], "", "3", "main", "1").split()[-1]
        self.assertEqual(settings.load()["role"], "main")
        key = files.load_key()

        # The same on the other laptop. A code that is not complete is asked for again.
        app._do(["remove"])
        self.set_up(["install"], "2", "", "K7QM-2XRD", code.lower().replace("-", " "))
        self.assertEqual(settings.load()["role"], "second")
        self.assertEqual(files.load_key(), key)
        self.assertEqual(len(key), 32)

    def test_a_paired_laptop_stays_paired(self):
        for role in ("main", "second"):
            with self.subTest(role):
                self.set_up(["install", role], "K7QM-2XRD-9HTB")
                key = files.load_key()
                self.set_up(["install"])
                self.assertEqual((settings.load()["role"], files.load_key()), (role, key))

    def test_a_laptop_that_lost_its_key_is_paired_again(self):
        settings.save(role="second")
        self.set_up(["install"], "2", "K7QM-2XRD-9HTB")
        self.assertTrue(files.load_key())

    def test_stopping_at_a_question_changes_nothing(self):
        self.assertRaises(KeyboardInterrupt, self.set_up, ["install"], "2", KeyboardInterrupt)
        self.assertEqual(os.listdir(self.folder), [])

    def test_other_desktops_are_refused_before_anything_changes(self):
        nobody = mock.Mock(side_effect=GLib.Error("nobody answers"))
        for session, version in (("x11", lambda: (6, 8)), ("wayland", lambda: (6, 2)), ("wayland", nobody)):
            with self.subTest(session), mock.patch.dict(os.environ, XDG_SESSION_TYPE=session), \
                 mock.patch.object(install, "kde_version", version):
                self.assertRaisesRegex(settings.SetupProblem, "KDE Plasma", self.set_up, ["install"])
        self.assertEqual(os.listdir(self.folder), [])

    def test_a_path_with_special_characters_is_refused(self):
        for path in ('/home/a"b/app', "/home/$HOME/app", "/home/100%/app"):
            with self.subTest(path), mock.patch.object(install, "_own_path", lambda path=path: path):
                self.assertRaisesRegex(settings.SetupProblem, "special characters", install.install, "main")
        self.assertEqual(os.listdir(self.folder), [])


class RunTest(unittest.TestCase):
    def test_a_failed_command_is_explained(self):
        self.assertRaisesRegex(settings.SetupProblem, "ls /no/such/file did not work: .*such", install._run, "ls",
                               "/no/such/file")
        install._run("true")


class ToggleTest(unittest.TestCase):
    def test_it_turns_off_what_runs_and_on_what_does_not(self):
        expected = {"active": "disable", "activating": "disable", "inactive": "enable", "failed": "enable"}
        for state, order in expected.items():
            ran = []
            with self.subTest(state), mock.patch.multiple(install, _run=lambda *command, ran=ran: ran.append(command),
                                                          notify=lambda title, text: None), \
                 mock.patch("subprocess.run", return_value=mock.Mock(stdout=f"{state}\n")):
                install.toggle()
                self.assertEqual(ran[0][3], order)


class OwnPathTest(unittest.TestCase):
    def test_another_appimage_that_opened_the_terminal_does_not_count(self):
        with mock.patch.dict(os.environ, APPIMAGE="/apps/Other.AppImage", APPDIR="/tmp/.mount_Other"), \
             mock.patch("sys.argv", ["/home/someone/laptop-second-screen"]):
            self.assertEqual(install._own_path(), "/home/someone/laptop-second-screen")

    def test_our_own_appimage_counts(self):
        mount = install.HERE.split("/laptop_second")[0]
        with mock.patch.dict(os.environ, APPIMAGE="/apps/Ours.AppImage", APPDIR=mount):
            self.assertEqual(install._own_path(), "/apps/Ours.AppImage")


class WindowRuleTest(unittest.TestCase):
    """Old KDE versions need our rule on a list. New ones would delete the user's own rules because of that list."""

    def written(self, version, rules, wanted):
        written = []
        with mock.patch.multiple(changes, _write=lambda *change: written.append(change[2:]),
                                 _read=lambda *place: rules, kde_version=lambda: version):
            changes._list_window_rule(wanted)
        return written

    def test_old_kde(self):
        for version in ((6, 3), (6, 7)):
            added = [("rules", f"mine,other,{APP_ID}"), ("count", "3")]
            self.assertEqual(self.written(version, "mine,other", True), added)
            self.assertEqual(self.written(version, f"mine,{APP_ID}", False), [("rules", "mine"), ("count", "1")])
            self.assertEqual(self.written(version, "", True), [("rules", APP_ID), ("count", "1")])

    def test_new_kde_is_left_alone(self):
        for version in ((6, 8), (6, 10), (7, 0)):
            self.assertEqual(self.written(version, "mine", True), [])


if __name__ == "__main__":
    unittest.main()
