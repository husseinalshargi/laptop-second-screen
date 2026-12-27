"""Putting the app into a laptop, and taking it out again."""
import os
import runpy
import tempfile
import unittest
from unittest import mock

from gi.repository import GLib
from stand_ins import APP, Computer

from laptop_second_screen import APP_ID, app, files, status
from laptop_second_screen.kde import changes
from laptop_second_screen.laptops import all_laptops, new_laptop
from laptop_second_screen.settings import SetupProblem
from laptop_second_screen.setup import install, packages, placing, services

KEY = b"\xab" * 32
START = os.path.abspath(f"{os.path.dirname(__file__)}/../../laptop-second-screen")


def pair(role, **more):
    laptop = new_laptop()
    laptop.save_key(KEY)
    laptop.save(role=role, name="kitchen", **more)
    services.add(laptop)
    return laptop


class InstallTest(unittest.TestCase):
    def setUp(self):
        self.computer = Computer(self)

    def test_the_service_and_the_menu_start_this_app(self):
        app._do(["install"])
        self.assertIn(f'ExecStart="{APP}" run\n', self.computer.read("app/app.service"))
        self.assertIn(f'\nExec="{APP}"\n', self.computer.read("app/app.desktop"))
        self.assertIn(f'\nExec="{APP}" toggle\n', self.computer.read("app/app.desktop"))
        self.assertIn(f"Icon={APP_ID}\n", self.computer.read("app/app.desktop"))
        self.assertIn(install.SERVICE, self.computer.running)

    def test_opening_the_app_only_installs_it_once(self):
        def opened(version="1", is_there=True):
            """Opens the app and returns true when that also installed it."""
            self.computer.ran.clear()
            with mock.patch("os.path.exists", lambda path: is_there and path == APP), \
                 mock.patch.multiple(placing, __version__=version), mock.patch.multiple(install, __version__=version):
                app._do([])
            self.assertIn("plasmawindowed", self.computer.ran[-1])
            return any(command.startswith("kpackagetool6") for command in self.computer.ran)

        self.assertTrue(opened())
        self.assertFalse(opened())
        self.assertTrue(opened(version="1.10"))
        self.assertTrue(opened(version="1.10", is_there=False))

        # An old download must not bring the old version back
        self.assertFalse(opened(version="1.9.1"))

    def test_opening_the_app_brings_a_package_that_is_gone(self):
        for there in (True, False):
            with mock.patch.object(packages, "are_there", lambda there=there: there), \
                 mock.patch.object(placing, "is_installed", lambda: True), \
                 mock.patch.object(app, "_install") as installed:
                app._do([])
            self.assertEqual(installed.called, not there)

    def test_the_app_starts_with_the_desktop_until_the_user_says_no(self):
        app._do(["install"])
        self.assertTrue(services.starts_with_desktop())
        services.start_with_desktop(False)

        # A new version must not turn it on again
        with mock.patch.multiple(install, __version__="9.9"):
            app._do(["install"])
        self.assertFalse(services.starts_with_desktop())
        self.assertIn(install.SERVICE, self.computer.running)

    def test_a_problem_is_shown_after_a_double_click(self):
        problem = SetupProblem("the disk is full")
        for has_kdialog in (True, False):
            with self.subTest(has_kdialog), mock.patch.object(app, "_do", side_effect=problem), \
                 mock.patch.object(app, "log"), mock.patch("sys.argv", ["app"]):
                self.computer.missing = set() if has_kdialog else {"kdialog"}
                self.computer.ran.clear()
                self.assertRaises(SystemExit, app.main)
                shown, = self.computer.ran
                self.assertTrue(shown.startswith("kdialog" if has_kdialog else "busctl"), shown)
                self.assertIn("the disk is full", shown)

    def test_even_a_problem_that_nobody_has_thought_of_is_shown(self):
        for problem in (OSError(28, "No space left on device"), GLib.Error("Timeout was reached")):
            with self.subTest(problem), mock.patch.object(app, "_do", side_effect=problem), \
                 mock.patch("sys.argv", ["app"]):
                self.computer.ran.clear()
                self.assertRaises(type(problem), app.main)
                shown, = self.computer.ran
                self.assertIn(str(problem), shown)

    def test_a_system_that_is_too_old_is_explained_after_a_double_click(self):
        for words in ([], ["run"]):
            with self.subTest(words), mock.patch("sys.version_info", (3, 12)), mock.patch("sys.stderr"), \
                 mock.patch("sys.argv", [START, *words]), mock.patch("shutil.which", lambda name: name), \
                 mock.patch("subprocess.call") as window:
                with self.assertRaises(SystemExit) as ended:
                    runpy.run_path(START)
                self.assertEqual((ended.exception.code, window.called), (78, not words))

    def test_the_window_shows_why_a_laptop_does_not_work(self):
        """systemd starts it again and again, and without a word the window would only say that it is connecting."""
        laptop = pair("main")
        with mock.patch("laptop_second_screen.main_laptop.service.run", side_effect=OSError("the disk is full")), \
             mock.patch.object(app, "tell") as tell, mock.patch("signal.signal"):
            self.assertRaises(OSError, app._run_laptop, laptop)
        self.assertEqual((tell.call_args[0][0], str(tell.call_args[0][1])), (status.PROBLEM, "the disk is full"))

    def test_the_window_comes_to_the_front(self):
        with mock.patch.dict(os.environ, XDG_ACTIVATION_TOKEN="from KDE"):
            services.open_window()
        *_, close, start = self.computer.ran
        self.assertRegex(close, "^systemctl --user stop app-.*@window.service$")
        self.assertIn("--setenv=XDG_ACTIVATION_TOKEN", start)

    def test_each_laptop_has_its_own_service_and_its_own_id(self):
        first, second = pair("main"), pair("main")
        self.assertEqual(self.computer.running, {first.service, second.service})
        for laptop, number in ((first, 1), (second, 2)):
            self.assertIn(f'ExecStart="{APP}" run {number}\n', self.computer.read(f"services/{laptop.service}"))
            self.assertIn("NoDisplay=true\n", self.computer.read(f"menu/{APP_ID}.Laptop{number}.desktop"))

    def test_a_new_version_keeps_laptops_and_starts_only_the_ones_that_are_on(self):
        laptops = pair("main"), pair("main")
        services.turn(laptops[1], False)
        self.computer.ran.clear()
        install.install()
        self.assertEqual([laptop.number for laptop in all_laptops()], [1, 2])
        self.assertFalse([command for command in self.computer.ran if "enable" in command and laptops[1].id in command])
        self.assertIn(f"systemctl --user --quiet try-restart {laptops[0].service}", self.computer.ran)

    def test_remove_leaves_nothing_behind_not_even_the_keys(self):
        own = {("kwinrc", "Effect-hidecursor", "InactivityDuration"): "30"}
        self.computer.kde = dict(own)
        install.install()
        pair("main")
        pair("second")
        self.assertNotEqual(self.computer.kde, own)
        app._do(["remove"])
        self.assertEqual(self.computer.files(), [])
        self.assertEqual(self.computer.kde, own)
        self.assertEqual(self.computer.running, set())

    def test_remove_works_with_broken_settings(self):
        pair("second")
        files.write_private(f"{files.CONFIG}/laptop-1/settings.json", "{ broken")
        app._do(["remove"])
        self.assertEqual((self.computer.files(), self.computer.kde), ([], {}))

    def test_broken_settings_do_not_make_this_a_second_laptop(self):
        pair("main")
        files.write_private(f"{files.CONFIG}/laptop-1/settings.json", "{ broken")
        before = dict(self.computer.kde)
        install.install()
        self.assertEqual(self.computer.kde, before)

    def test_kde_gets_its_settings_back_with_the_last_laptop_that_needs_them(self):
        laptops = [pair("main") for _ in range(3)]
        ours = {place[:3] for place in changes.ON_MAIN_LAPTOP}
        services.delete(laptops[0])
        self.assertEqual(set(self.computer.kde), ours)

        # With a mistake in its settings, nobody knows what the last one needs
        files.write_private(f"{files.CONFIG}/laptop-3/settings.json", "{ broken")
        services.delete(laptops[1])
        self.assertEqual(set(self.computer.kde), ours)
        services.delete(laptops[2])
        self.assertEqual(self.computer.kde, {})

    def test_other_desktops_are_refused_before_anything_changes(self):
        nobody = mock.Mock(side_effect=GLib.Error("nobody answers"))
        for session, version in (("x11", lambda: (6, 8)), ("wayland", lambda: (6, 2)), ("wayland", nobody)):
            with self.subTest(session), mock.patch.dict(os.environ, XDG_SESSION_TYPE=session), \
                 mock.patch.object(install, "kde_version", version):
                self.assertRaisesRegex(SetupProblem, "KDE Plasma", app._do, ["install"])
        self.assertEqual(self.computer.files(), [])

    def test_a_path_with_special_characters_is_refused(self):
        for path in ('/home/a"b/app', "/home/$HOME/app", "/home/100%/app"):
            with self.subTest(path), mock.patch.object(install, "own_path", lambda path=path: path):
                self.assertRaisesRegex(SetupProblem, "special characters", install.install)
        self.assertEqual(self.computer.files(), [])


class ToggleTest(unittest.TestCase):
    def test_all_go_off_together_and_come_on_together(self):
        computer = Computer(self)
        laptops = pair("main"), pair("main")
        services.turn(laptops[0], False)
        services.toggle()
        self.assertEqual(computer.running, {install.SERVICE})
        services.toggle()
        self.assertEqual(computer.running, {install.SERVICE, *(laptop.service for laptop in laptops)})

        # A laptop with a problem counts as on, so the keys can turn it off
        computer.said = {laptop.service: "problem: it broke" for laptop in laptops}
        services.toggle()
        self.assertEqual(computer.running, {install.SERVICE})

        # The same when its service has given up
        services.toggle()
        computer.running, computer.failed = {install.SERVICE}, {laptop.service for laptop in laptops}
        services.toggle()
        self.assertEqual([laptop.is_on() for laptop in laptops], [False, False])
        services.toggle()
        self.assertEqual(computer.running, {install.SERVICE, *(laptop.service for laptop in laptops)})

    def test_removing_the_only_laptop_of_a_mode_leaves_that_mode(self):
        Computer(self)
        shares, receives = pair("main"), pair("second")
        services.turn(receives, True)
        self.assertEqual(services.mode(), "second")
        services.delete(receives)
        self.assertEqual(services.mode(), "main")
        services.toggle()
        self.assertTrue(shares.is_on())

    def test_the_keys_only_turn_on_what_this_laptop_does(self):
        computer = Computer(self)
        shares, receives = pair("main"), pair("second")
        services.turn(shares, True)
        for _ in range(2):
            services.toggle()
        self.assertEqual(computer.running, {install.SERVICE, shares.service})
        services.turn(receives, True)
        for _ in range(2):
            services.toggle()
        self.assertEqual(computer.running, {install.SERVICE, receives.service})

    def test_the_keys_also_start_the_app(self):
        """It does not run when it does not start with the desktop."""
        computer = Computer(self)
        laptop = pair("main")
        services.turn(laptop, False)
        services.toggle()
        self.assertEqual(computer.running, {install.SERVICE, laptop.service})

    def test_without_a_laptop_the_keys_say_so(self):
        Computer(self)
        with mock.patch.object(services, "notify") as notify:
            services.toggle()
        self.assertIn("no second screen", notify.call_args[0][0])


class OldVersionTest(unittest.TestCase):
    """Version 0.1 knew only one laptop, and kept everything in one folder."""

    def test_the_laptop_stays_paired(self):
        for role in ("main", "second"):
            with self.subTest(role):
                computer = Computer(self)
                files.write_private(f"{files.CONFIG}/secret", KEY.hex())
                files.write_private(f"{files.CONFIG}/settings.json",
                                    f'{{"role": "{role}", "side": "left", "max_mbit": 40}}')
                files.remember("address", "192.168.1.20")
                files.remember("before", '[["kwinrc", "Plugins", "hidecursorEnabled", "false"]]')
                computer.enabled.add(install.SERVICE)
                install.install()

                laptop, = all_laptops()
                mine = laptop.settings()
                self.assertEqual((laptop.key(), laptop.recall("address")), (KEY, "192.168.1.20"))
                self.assertEqual((mine["role"], mine["side"], mine["max_mbit"]), (role, "left", 40))
                self.assertIn(laptop.service, computer.running)

                # When something stops this halfway, the next time must not bring a second laptop
                files.write_private(f"{files.CONFIG}/secret", KEY.hex())
                install.install()
                self.assertEqual(len(all_laptops()), 1)

                # What was in KDE before the old version still comes back
                install.remove()
                self.assertEqual(computer.files(), [])
                self.assertEqual(computer.kde, {("kwinrc", "Plugins", "hidecursorEnabled"): "false"})


    def test_a_laptop_that_was_off_stays_off(self):
        computer = Computer(self)
        files.write_private(f"{files.CONFIG}/secret", KEY.hex())
        files.write_private(f"{files.CONFIG}/settings.json", '{"role": "main"}')
        install.install()
        laptop, = all_laptops()
        self.assertEqual((laptop.key(), computer.running), (KEY, {install.SERVICE}))

        # But the app starts with the desktop again. In the old version, both was the same switch.
        self.assertEqual(computer.enabled, {install.SERVICE})


class PlacingTest(unittest.TestCase):
    def test_another_appimage_that_opened_the_terminal_does_not_count(self):
        with mock.patch.dict(os.environ, APPIMAGE="/apps/Other.AppImage", APPDIR="/tmp/.mount_Other"), \
             mock.patch("sys.argv", ["/home/someone/laptop-second-screen"]):
            self.assertEqual(placing.own_path(), "/home/someone/laptop-second-screen")

    def test_our_own_appimage_counts(self):
        mount = placing.HERE.split("/laptop_second")[0]
        with mock.patch.dict(os.environ, APPIMAGE="/apps/Ours.AppImage", APPDIR=mount):
            self.assertEqual(placing.own_path(), "/apps/Ours.AppImage")

    def test_a_download_moves_to_a_place_where_it_can_stay(self):
        with tempfile.TemporaryDirectory() as home:
            download = f"{home}/Downloads/Laptop-Second-Screen-x86_64 (1).AppImage"
            files.write_private(download, "the app")
            with mock.patch.dict(os.environ, HOME=home, APPIMAGE=download), \
                 mock.patch.object(placing, "own_path", lambda: os.environ["APPIMAGE"]):
                for _ in range(2):
                    placing.settle()
                    self.assertEqual(os.path.dirname(os.environ["APPIMAGE"]), f"{home}/Applications")
                self.assertEqual(len(os.listdir(f"{home}/Applications")), 1)

    def test_a_failed_command_is_explained(self):
        with self.assertRaisesRegex(SetupProblem, "ls /no/such/file did not work: .*such"):
            placing.run("ls", "/no/such/file")
        placing.run("true")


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

    def test_the_picture_only_has_the_keyboard_while_it_is_needed(self):
        """KDE jumps to a new window that may have it."""
        computer = Computer(self)
        changes.make("second")
        place = "kwinrulesrc", APP_ID, "acceptfocus"
        self.assertEqual(computer.kde[place], "false")
        computer.ran.clear()
        changes.let_type(False)
        self.assertEqual(computer.ran, [], "most people never need it")
        changes.let_type(True)
        self.assertEqual(computer.kde[place], "true")

        # KDE's window manager can crash in this moment
        computer.missing.add("kwin")
        changes.let_type(False)
        self.assertEqual(computer.kde[place], "false")
        computer.missing.clear()

        # An update of the app in this moment, and then the end of the connection
        changes.let_type(True)
        changes.make("second")
        self.assertEqual(computer.kde[place], "false")
        changes.let_type(False)
        self.assertEqual(computer.kde[place], "false")

    def test_an_update_takes_the_picture_down_from_the_highest_layer(self):
        """Until version 1.1.1, it was even above KDE's start menu."""
        computer = Computer(self)
        old = {("kwinrulesrc", APP_ID, "layer"): "fullscreen", ("kwinrulesrc", APP_ID, "layerrule"): "2"}
        computer.kde |= old
        changes.make("second")
        self.assertEqual(old.keys() & computer.kde.keys(), set())
        self.assertEqual(computer.kde["kwinrulesrc", APP_ID, "above"], "true")

    def test_new_kde_is_left_alone(self):
        for version in ((6, 8), (6, 10), (7, 0)):
            self.assertEqual(self.written(version, "mine", True), [])


if __name__ == "__main__":
    unittest.main()
