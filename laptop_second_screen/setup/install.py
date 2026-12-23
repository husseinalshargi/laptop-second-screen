"""Puts the app into this laptop, takes it out again, and turns it on or off."""
import os
import shutil
import subprocess
import sys
from contextlib import suppress

from gi.repository import GLib

from .. import APP_ID
from ..dbus import kde_version, notify
from ..files import CONFIG, STATE, recall, remember, write_private
from ..kde import changes
from ..settings import SetupProblem

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")

# KEEP this name in this form. KDE's System Monitor then shows the service as an app,
# with its own name, icon, memory and processor use.
SERVICE = f"app-{APP_ID}.service"

# Each template, and where it goes
FILES = {
    "app.service": f"{os.path.dirname(CONFIG)}/systemd/user/{SERVICE}",
    "app.desktop": f"{DATA}/applications/{APP_ID}.desktop",
    "icon.svg": f"{DATA}/icons/hicolor/scalable/apps/{APP_ID}.svg",
}


def check_kde():
    """Raises SetupProblem when this desktop cannot have an extra screen."""
    # In another desktop, nobody answers the question for KDE's version
    with suppress(GLib.Error):
        if os.environ.get("XDG_SESSION_TYPE") == "wayland" and kde_version() >= (6, 3):
            return
    raise SetupProblem("The app needs KDE Plasma 6.3 or newer with Wayland.")


def install(role):
    """Sets this laptop up as "main" or "second" and starts the service. It is fine to run this again."""
    # These characters mean something special in the service file
    app = _own_path()
    if set(app) & set('"\\$%`\n'):
        raise SetupProblem(f"move the app to a folder without special characters first: {app}")

    # Remember the role first, so remove() can clean up even when something below fails
    before = recall("role")
    if before and before != role:
        changes.take_back(before)
    remember("role", role)

    for template, path in FILES.items():
        with open(f"{HERE}/templates/{template}", encoding="utf-8") as file:
            write_private(path, file.read().replace("@APP@", app).replace("@ID@", APP_ID))
    changes.make(role)

    # Let KDE find the menu entry and its shortcut, then start the service
    _run("kbuildsycoca6")
    _run("systemctl", "--user", "daemon-reload")
    _run("systemctl", "--user", "--quiet", "enable", SERVICE)
    _run("systemctl", "--user", "restart", SERVICE)


def remove():
    """Takes out everything that install() put in, also the settings and the key."""
    if os.path.exists(FILES["app.service"]):
        _run("systemctl", "--user", "--quiet", "disable", "--now", SERVICE)
    for path in FILES.values():
        if os.path.exists(path):
            os.remove(path)
    if role := recall("role"):
        changes.take_back(role)
    _run("kbuildsycoca6")
    _run("systemctl", "--user", "daemon-reload")
    for folder in (CONFIG, STATE):
        shutil.rmtree(folder, ignore_errors=True)


def toggle():
    """Turns the second screen on or off. It stays that way after a restart."""
    answer = subprocess.run(["systemctl", "--user", "is-active", SERVICE], capture_output=True, text=True, check=False)

    # "activating" means that the service had a problem and is about to try again
    is_on = answer.stdout.strip() in ("active", "activating")
    _run("systemctl", "--user", "--quiet", "disable" if is_on else "enable", "--now", SERVICE)
    if is_on:
        notify("Second screen is off", "It stays off until you turn it on again.")
    else:
        notify("Second screen is on", "It appears when both laptops are on.")


def _own_path():
    """Where this app is. APPIMAGE can also belong to another app that opened this terminal."""
    mount = os.environ.get("APPDIR")
    if mount and HERE.startswith(f"{mount}/"):
        return os.environ["APPIMAGE"]
    return os.path.abspath(sys.argv[0])


def _run(*command):
    """Runs a command. What it says is only shown when it fails."""
    result = subprocess.run(command, capture_output=True, text=True, check=False)
    if result.returncode:
        raise SetupProblem(f"{' '.join(command)} did not work: {result.stderr.strip()}")
