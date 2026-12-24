"""Which packages get installed on which system, with stand-ins for every command."""
import contextlib
import io
import unittest
from unittest import mock

from laptop_second_screen.settings import SetupProblem
from laptop_second_screen.setup import packages

# What /etc/os-release says on real systems
FAMILIES = {
    "arch": [{"ID": "arch"}, {"ID": "cachyos", "ID_LIKE": "arch"}, {"ID": "manjaro", "ID_LIKE": "arch"}],
    "debian": [{"ID": "debian"}, {"ID": "ubuntu", "ID_LIKE": "debian"}, {"ID": "neon", "ID_LIKE": "ubuntu debian"}],
    "fedora": [{"ID": "fedora"}, {"ID": "nobara", "ID_LIKE": "fedora"}],
    "suse": [{"ID": "opensuse-tumbleweed", "ID_LIKE": "opensuse suse"},
             {"ID": "opensuse-leap", "ID_LIKE": "suse opensuse"}],
}


class PackagesTest(unittest.TestCase):
    def setUp(self):
        self.there, self.asked = [], []
        for patch in (mock.patch.multiple(packages, _works=lambda command: command.split()[-1] in self.there,
                                          _has=lambda system, package: package in self.there,
                                          _as_admin=self.asked.append, are_there=lambda: True),
                      mock.patch("os.geteuid", lambda: 1000), mock.patch("sys.stdin", mock.Mock(isatty=lambda: True)),
                      contextlib.redirect_stdout(io.StringIO())):
            patch.__enter__()
            self.addCleanup(patch.__exit__, None, None, None)

    def on(self, facts):
        return mock.patch("platform.freedesktop_os_release", lambda: facts)

    def test_each_system_gets_its_own_packages(self):
        for family, systems in FAMILIES.items():
            for facts in systems:
                self.asked.clear()
                with self.subTest(facts["ID"]), self.on(facts):
                    packages.install_missing()
                    self.assertEqual(self.asked, [self.command(family)])

    def command(self, family, *answer):
        """The answer comes before the packages. Behind them, openSUSE takes it for one more package."""
        wanted = packages.SYSTEMS[family]
        return " ".join([wanted.add, *answer, *wanted.packages])

    def test_only_what_is_missing_gets_installed(self):
        self.there = [name for name in packages.SYSTEMS["arch"].packages if name != "avahi"]
        with self.on({"ID": "arch"}):
            packages.install_missing()
        self.assertEqual(self.asked, ["pacman --sync --needed avahi"])

    def test_debian_first_asks_what_there_is(self):
        """A fresh system does not know any package yet, and an old list has versions that are gone.

        One broken source of the user makes the update fail. Then the installation has to go on.
        """
        self.there = [name for name in packages.SYSTEMS["debian"].packages if name != "avahi-daemon"]
        with self.on({"ID": "debian"}):
            packages.install_missing()
        self.assertEqual(self.asked, ["apt-get update; apt-get install avahi-daemon"])

    def test_a_system_that_only_changes_with_a_restart(self):
        """Fedora Kinoite, for example. It has an empty stand-in for openh264, and only one of the two can be there."""
        self.there = [name for name in packages.SYSTEMS["fedora"].packages if "openh264" not in name]
        for more, command in (([], "rpm-ostree install gstreamer1-plugin-openh264 openh264"),
                              (["noopenh264"], "rpm-ostree override remove noopenh264 "
                                               "--install gstreamer1-plugin-openh264 --install openh264")):
            self.there += more
            with self.subTest(more), self.on({"ID": "fedora"}), \
                 mock.patch("os.path.exists", lambda path: path == "/run/ostree-booted"):
                self.assertRaisesRegex(SetupProblem, f"\n\nsudo {command}$", packages.install_missing)
        self.assertEqual(self.asked, [])

    def test_without_a_terminal_nobody_has_to_answer_a_question(self):
        for family, systems in FAMILIES.items():
            with self.subTest(family), self.on(systems[0]), mock.patch("sys.stdin", mock.Mock(isatty=lambda: False)), \
                 mock.patch.object(packages, "notify") as notify:
                self.asked.clear()
                packages.install_missing()
                self.assertEqual(self.asked, [self.command(family, packages.SYSTEMS[family].yes)])
                self.assertIn("window opens", notify.call_args[0][0])

    def test_a_ready_system_never_asks_for_the_password(self):
        self.there = [*packages.SYSTEMS["fedora"].packages, "avahi-daemon"]
        with self.on({"ID": "fedora"}):
            packages.prepare()
        self.assertEqual(self.asked, [])

    def test_a_stopped_avahi_gets_started(self):
        self.there = packages.SYSTEMS["arch"].packages
        with self.on({"ID": "arch"}):
            packages.prepare()
        self.assertEqual(self.asked, ["systemctl enable --now avahi-daemon"])

    def test_an_unknown_system_is_left_alone(self):
        self.there = ["avahi-daemon"]
        with self.on({"ID": "nixos"}):
            packages.prepare()
            with mock.patch.object(packages, "are_there", lambda: False):
                self.assertRaisesRegex(SetupProblem, "Please install PyGObject", packages.prepare)
        self.assertEqual(self.asked, [])

    def test_the_app_refuses_to_start_with_sudo(self):
        with mock.patch("os.geteuid", lambda: 0):
            self.assertRaisesRegex(SetupProblem, "without sudo", packages.prepare)
        self.assertEqual(self.asked, [])


class CommandTest(unittest.TestCase):
    def test_debian_also_talks_about_packages_that_are_not_there(self):
        """It answers without an error when another package only mentions this one."""
        for code, said, there in ((0, "installed", True), (0, "not-installed", False), (0, "config-files", False),
                                  (1, "", False)):
            with self.subTest(said), \
                 mock.patch("subprocess.run", return_value=mock.Mock(returncode=code, stdout=said)) as run:
                self.assertEqual(packages._has(packages.SYSTEMS["debian"], "avahi-daemon"), there)
                self.assertEqual(run.call_args[0][0][-2:], ["--showformat=${db:Status-Status}", "avahi-daemon"])

    def test_the_others_say_nothing_or_the_version(self):
        for code, said, there in ((0, "", True), (0, "avahi-0.9.1.x86_64\n", True), (1, "is not installed", False)):
            with self.subTest(said), \
                 mock.patch("subprocess.run", return_value=mock.Mock(returncode=code, stdout=said)):
                self.assertEqual(packages._has(packages.SYSTEMS["fedora"], "avahi"), there)

    def test_a_message_that_nobody_can_show_stops_nothing(self):
        with mock.patch("subprocess.run", side_effect=FileNotFoundError("busctl")) as run:
            packages.notify("Installing")
        self.assertTrue(run.called)

    def test_a_failed_command_is_explained(self):
        for name in ("false", "/no/such/program", "true; false"):
            with self.subTest(name), contextlib.redirect_stdout(io.StringIO()) as shown, \
                 mock.patch("subprocess.run", self.without_sudo(packages.subprocess.run)):
                self.assertRaisesRegex(SetupProblem, "in a terminal to see why", packages._as_admin, f"{name} package")
                self.assertIn(f"sudo {name.split()[-1]} package", shown.getvalue())

    def test_the_shown_command_can_be_copied(self):
        with contextlib.redirect_stdout(io.StringIO()) as shown, mock.patch("subprocess.run"):
            packages._as_admin("apt-get update; apt-get install avahi-daemon")
        self.assertIn("    sudo apt-get update; sudo apt-get install avahi-daemon\n", shown.getvalue())

    def without_sudo(self, run):
        return lambda command, **options: run(command[1:], **options)


if __name__ == "__main__":
    unittest.main()
