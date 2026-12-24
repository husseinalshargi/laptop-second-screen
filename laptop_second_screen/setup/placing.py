"""Puts service files, menu entries and icons in their places. The templates folder has them with gaps to fill in."""
import os
import re
import shutil
import subprocess
import sys

from .. import APP_ID, __version__
from ..files import CONFIG, recall, write_private
from ..settings import SetupProblem

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")

# The app's own service. KEEP this name in this form. KDE's System Monitor then shows it as an app,
# with its own name, icon, memory and processor use.
SERVICE = f"app-{APP_ID}.service"

# Where systemd and KDE look
SERVICES = f"{os.path.dirname(CONFIG)}/systemd/user"
MENU = f"{DATA}/applications"
ICONS = f"{DATA}/icons/hicolor/scalable/apps"


def place(template, path, number=""):
    """Fills in one template and writes it to its place."""
    with open(f"{HERE}/templates/{template}", encoding="utf-8") as file:
        text = file.read()
    for gap, word in (("@APP@", own_path()), ("@ID@", APP_ID), ("@NUMBER@", str(number))):
        text = text.replace(gap, word)
    write_private(path, text)


def own_path():
    """Where this app is. APPIMAGE can also belong to another app that opened this terminal."""
    mount = os.environ.get("APPDIR")
    if mount and HERE.startswith(f"{mount}/"):
        return os.environ["APPIMAGE"]
    return os.path.abspath(sys.argv[0])


def run(*command):
    """Runs a command. What it says is only shown when it fails."""
    result = subprocess.run(command, capture_output=True, text=True, check=False)
    if result.returncode:
        raise SetupProblem(f"{' '.join(command)} did not work: {result.stderr.strip()}")


def systemctl(*words):
    run("systemctl", "--user", "--quiet", *words)


def is_installed():
    """False the first time, for a newer version, and when the installed app is not in its place anymore."""
    version, _, path = recall("installed").partition(" ")
    return _numbers(version) >= _numbers(__version__) and os.path.exists(path)


def _numbers(version):
    return [int(number) for number in re.findall(r"\d+", version)]


def settle():
    """Copies the AppImage to the folder Applications, because people delete their downloads."""
    app = own_path()
    stays = os.path.expanduser(f"~/Applications/Laptop-Second-Screen-{os.uname().machine}.AppImage")
    if not app.endswith(".AppImage") or app == stays:
        return
    os.makedirs(os.path.dirname(stays), exist_ok=True)

    # Copy next to the old version and then swap them, because the old one may be running
    shutil.copy2(app, f"{stays}.new")
    os.replace(f"{stays}.new", stays)
    os.environ["APPIMAGE"] = stays
