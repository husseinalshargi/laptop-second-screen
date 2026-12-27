"""A stand-in for everything outside of the app: systemd, KDE, and the folders in the user's home."""
import os
import tempfile
from unittest import mock

from gi.repository import GLib

from laptop_second_screen import files
from laptop_second_screen.kde import changes, windows
from laptop_second_screen.setup import install, old_version, packages, placing, services

APP = "/home/someone/My Apps/app.AppImage"


class Computer:
    """While a test runs, the app only sees this computer. It remembers what the app does to it."""

    def __init__(self, test):
        folder = tempfile.TemporaryDirectory()
        test.addCleanup(folder.cleanup)
        self.folder = folder.name

        # The services that run, that start with the desktop and that have failed, and what they say
        self.running, self.enabled, self.failed, self.said = set(), set(), set(), {}

        # KDE's settings, all commands that ran, and the ones that are not there
        self.kde, self.ran, self.missing = {}, [], set()

        config, state = f"{self.folder}/config", f"{self.folder}/state"
        places = {"SERVICES": f"{self.folder}/services", "MENU": f"{self.folder}/menu"}
        for patch in (mock.patch.multiple(files, CONFIG=config, STATE=state),
                      mock.patch.multiple(install, CONFIG=config, STATE=state,
                                          FILES={name: f"{self.folder}/app/{name}" for name in install.FILES},
                                          kde_version=lambda: (6, 8)),
                      mock.patch.multiple(services, notify=lambda *words: None, **places),
                      mock.patch.multiple(old_version, CONFIG=config, MENU=places["MENU"],
                                          _kde_knows_the_keys=lambda: False),
                      mock.patch.multiple(packages, prepare=lambda: None, are_there=lambda: True),
                      mock.patch.multiple(changes, kde_version=lambda: (6, 8), _reload_kwin=lambda command: None,
                                          _reconfigure=self.reconfigure,
                                          _desktop_ids=lambda: ["one"], _create_desktop=lambda: None),
                      mock.patch.object(windows, "_tell_kwin", lambda *words: None),
                      mock.patch.multiple(placing, own_path=lambda: APP, settle=lambda: None),
                      mock.patch.object(install, "own_path", lambda: APP),
                      mock.patch("subprocess.run", self.run),
                      mock.patch.dict(os.environ, XDG_SESSION_TYPE="wayland")):
            patch.start()
            test.addCleanup(patch.stop)

    def run(self, command, **_options):
        if command[0] in self.missing:
            raise FileNotFoundError(command[0])
        self.ran.append(" ".join(command))
        answer = getattr(self, f"_{command[0]}", lambda words: "")(command[1:])
        return mock.Mock(returncode=0 if answer is not None else 1, stdout=answer, stderr="")

    def reconfigure(self):
        if "kwin" in self.missing:
            raise GLib.Error("The name org.kde.KWin was not provided by any .service files")

    def files(self):
        """All files that the app has made, without the folder."""
        return sorted(os.path.relpath(f"{path}/{name}", self.folder)
                      for path, _, names in os.walk(self.folder) for name in names)

    def read(self, name):
        with open(f"{self.folder}/{name}", encoding="utf-8") as file:
            return file.read()

    def _systemctl(self, words):
        """Returns None when systemd would say no."""
        service = words[-1]
        if "show" in words:
            state = "failed" if service in self.failed else "active" if service in self.running else "inactive"
            return f"ActiveState={state}\nStatusText={self.said.get(service, '')}\n"
        if "is-active" in words or "is-enabled" in words:
            return "yes" if service in (self.running if "is-active" in words else self.enabled) else None
        if "reset-failed" in words:
            self.failed.discard(service)
        if "disable" in words:
            self.enabled.discard(service)
        elif "enable" in words:
            self.enabled.add(service)
        if "stop" in words or ("disable" in words and "--now" in words):
            self.running.discard(service)
        if "start" in words or "restart" in words:
            self.failed.discard(service)
            self.running.add(service)

            # The app's service does this as soon as it runs
            if service == install.SERVICE:
                services.start_laptops()
        return ""

    def _kreadconfig6(self, words):
        return self.kde.get((words[1], words[3], words[5]), "")

    def _kwriteconfig6(self, words):
        place = words[2], words[4], words[6]
        if words[-1] == "--delete":
            self.kde.pop(place, None)
        else:
            self.kde[place] = words[-1]
        return ""
