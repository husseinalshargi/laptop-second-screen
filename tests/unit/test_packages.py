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
        for patch in (mock.patch.multiple(packages, _works=self.works, _as_admin=self.asked.append,
                                          are_there=lambda: True),
                      mock.patch("os.geteuid", lambda: 1000), mock.patch("sys.stdin", mock.Mock(isatty=lambda: True)),
                      contextlib.redirect_stdout(io.StringIO())):
            patch.__enter__()
            self.addCleanup(patch.__exit__, None, None, None)

    def works(self, command):
        return command.split()[-1] in self.there

    def on(self, facts):
        return mock.patch("platform.freedesktop_os_release", lambda: facts)

    def test_each_system_gets_its_own_packages(self):
        for family, systems in FAMILIES.items():
            for facts in systems:
                self.asked.clear()
                with self.subTest(facts["ID"]), self.on(facts):
                    packages.install_missing()
                    wanted = packages.SYSTEMS[family]
                    self.assertEqual(self.asked, [" ".join([wanted.add, *wanted.packages])])

    def test_only_what_is_missing_gets_installed(self):
        self.there = [name for name in packages.SYSTEMS["arch"].packages if name != "avahi"]
        with self.on({"ID": "arch"}):
            packages.install_missing()
        self.assertEqual(self.asked, ["pacman --sync --needed avahi"])

    def test_without_a_terminal_nobody_has_to_answer_a_question(self):
        for family, systems in FAMILIES.items():
            with self.subTest(family), self.on(systems[0]), mock.patch("sys.stdin", mock.Mock(isatty=lambda: False)), \
                 mock.patch.object(packages, "notify") as notify:
                self.asked.clear()
                packages.install_missing()
                program, answer, *_ = self.asked[0].split()
                self.assertEqual((program, answer),
                                 (packages.SYSTEMS[family].add.split()[0], packages.SYSTEMS[family].yes))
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
    def test_a_message_that_nobody_can_show_stops_nothing(self):
        with mock.patch("subprocess.run", side_effect=FileNotFoundError("busctl")) as run:
            packages.notify("Installing")
        self.assertTrue(run.called)

    def test_a_failed_command_is_explained(self):
        for name in ("false", "/no/such/program"):
            with self.subTest(name), contextlib.redirect_stdout(io.StringIO()) as shown, \
                 mock.patch("subprocess.run", self.without_sudo(packages.subprocess.run)):
                self.assertRaisesRegex(SetupProblem, "did not work", packages._as_admin, f"{name} package")
                self.assertIn(f"sudo {name} package", shown.getvalue())

    def without_sudo(self, run):
        return lambda command, **options: run(command[1:], **options)


if __name__ == "__main__":
    unittest.main()
