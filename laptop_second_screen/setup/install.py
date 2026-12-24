"""Puts the app into this laptop, and takes it out again."""
import json
import os
import shutil
import tempfile
from contextlib import suppress

from gi.repository import GLib

from .. import APP_ID, __version__
from ..dbus import kde_version
from ..files import CONFIG, STATE, remember
from ..kde import changes
from ..laptops import all_laptops
from ..settings import SetupProblem
from . import old_version, services
from .placing import HERE, ICONS, MENU, SERVICE, SERVICES, own_path, place, run, systemctl

# Each template, and where it goes
FILES = {
    "app.service": f"{SERVICES}/{SERVICE}",
    "app.desktop": f"{MENU}/{APP_ID}.desktop",
    "icon.svg": f"{ICONS}/{APP_ID}.svg",
}

# The window and the icon in the bar are a part of Plasma, KDE's desktop. It has its own tool to add such parts.
WINDOW = os.path.abspath(f"{HERE}/../window/plasma")
PLASMA = "kpackagetool6", "--type", "Plasma/Applet"


def check_kde():
    """Raises SetupProblem when this desktop cannot have an extra screen."""
    # In another desktop, nobody answers the question for KDE's version
    with suppress(GLib.Error):
        if os.environ.get("XDG_SESSION_TYPE") == "wayland" and kde_version() >= (6, 3):
            return
    raise SetupProblem("The app needs KDE Plasma 6.3 or newer with Wayland.")


def install():
    """Puts the app into this laptop and starts it. It is fine to run this again."""
    # These characters mean something special in the service file
    if set(own_path()) & set('"\\$%`\n'):
        raise SetupProblem(f"Move the app to a folder without special characters first: {own_path()}")

    old_version.bring_over()
    for template, path in FILES.items():
        place(template, path)
    _add_window()

    # The paired laptops stay. A new version may have changed their files or their settings in KDE.
    laptops = all_laptops()
    for laptop in laptops:
        services.write(laptop)
        if role := laptop.role():
            changes.make(role)

    services.tell_everybody()
    services.start_with_desktop(services.starts_with_desktop())

    # Start the new version. The app's service then starts every laptop that is on.
    for laptop in laptops:
        systemctl("try-restart", laptop.service)
    systemctl("restart", SERVICE)
    remember("installed", f"{__version__} {own_path()}")


def remove():
    """Takes out everything that install() put in, also the settings and the keys."""
    services.close_window()
    for laptop in all_laptops():
        services.delete(laptop)
    with suppress(SetupProblem):
        systemctl("disable", "--now", SERVICE)
    for path in FILES.values():
        with suppress(FileNotFoundError):
            os.remove(path)
    with suppress(SetupProblem):
        run(*PLASMA, "--remove", APP_ID)
    services.tell_everybody()
    for folder in (CONFIG, STATE):
        shutil.rmtree(folder, ignore_errors=True)


def make_window(folder):
    """Makes the package for Plasma in this folder, and returns where it is.

    KEEP the version in the path of the window's files. Plasma remembers every file until the next sign-in,
    so an update with the same paths would still show the old window.
    """
    package = shutil.copytree(WINDOW, f"{folder}/{APP_ID}")
    os.rename(f"{package}/contents/window", f"{package}/contents/{__version__}")
    with open(f"{package}/metadata.json", encoding="utf-8") as file:
        facts = json.load(file)
    facts["KPlugin"]["Version"] = __version__
    with open(f"{package}/metadata.json", "w", encoding="utf-8") as file:
        json.dump(facts, file)
    return package


def _add_window():
    """Adds the window to Plasma, or brings its newest version."""
    with tempfile.TemporaryDirectory() as folder:
        package = make_window(folder)
        try:
            run(*PLASMA, "--upgrade", package)
        except SetupProblem:
            run(*PLASMA, "--install", package)
