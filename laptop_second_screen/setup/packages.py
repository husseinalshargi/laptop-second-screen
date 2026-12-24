"""The packages that the app needs on each system, and how it installs the missing ones.

KEEP this file free of everything that needs these packages. It runs before they are there.
"""
import os
import platform
import subprocess
import sys
from collections import namedtuple
from contextlib import suppress

from .. import APP_NAME
from ..settings import SetupProblem

# has: this command fails when a package is not there
# add: this command installs packages
# yes: this word goes behind its first one, so it installs without a question
System = namedtuple("System", "has add yes packages")

# The names are the ones in /etc/os-release. After a change, look at the check on GitHub. It tries all of them for real.
SYSTEMS = {
    "arch": System("pacman --deptest", "pacman --sync --needed", "--noconfirm", [
        "python-gobject", "gst-plugin-pipewire", "gst-plugin-va", "gst-plugins-bad", "avahi",
    ]),
    "debian": System("dpkg-query --show", "apt-get install", "--yes", [
        "python3-gi", "gir1.2-gst-plugins-base-1.0", "gstreamer1.0-pipewire", "gstreamer1.0-plugins-bad",
        "gstreamer1.0-plugins-ugly", "gstreamer1.0-libav", "avahi-daemon",
    ]),
    "fedora": System("rpm --query", "dnf install", "--assumeyes", [
        "python3-gobject", "pipewire-gstreamer", "gstreamer1-plugins-bad-free", "gstreamer1-plugin-openh264",
        "openh264", "avahi",
    ]),
    # openSUSE puts the version of Python into the name, for example python313-gobject
    "suse": System("rpm --query", "zypper install", "--non-interactive", [
        f"python3{sys.version_info.minor}-gobject", "typelib-1_0-Gst-1_0", "typelib-1_0-GstApp-1_0",
        "gstreamer-plugin-pipewire", "gstreamer-plugins-bad", "avahi",
    ]),
}


def are_there():
    """False when Python cannot load what the app is built on."""
    try:
        import gi
        gi.require_version("GstApp", "1.0")
    except (ImportError, ValueError):
        return False
    return True


def check():
    """Raises SetupProblem when something is missing, for example after an upgrade of the system."""
    if not are_there():
        raise SetupProblem("PyGObject or GStreamer is missing. Open the app again, then it installs what is missing.")


def prepare():
    """Gets the system ready for the app. It only asks for the password when something is missing."""
    # Started with sudo, the app would set up the administrator's desktop and not the user's
    if os.geteuid() == 0:
        raise SetupProblem("Start this without sudo. It asks for the password when it needs it.")

    install_missing()
    if not are_there():
        raise SetupProblem("The app cannot install what it needs on this system. Please install PyGObject, Avahi, "
                           "and GStreamer with the plugins for PipeWire and VA and the ones called bad.")

    # Avahi finds the other laptop. Not every system starts it by itself.
    if not _works("systemctl is-active avahi-daemon"):
        print("Turning on Avahi, which finds the other laptop. This needs your password.")
        _as_admin("systemctl enable --now avahi-daemon")


def install_missing():
    """Installs the packages that are not there yet, when the app knows how to do that on this system."""
    system = _this_system()
    missing = [package for package in system.packages if not _works(f"{system.has} {package}")] if system else []
    if not missing:
        return
    print("Installing what is missing. This needs your password.")

    # Without a terminal nobody can answer a question, so KDE's password window has to be enough
    program, *rest = system.add.split()
    if not sys.stdin.isatty():
        program += f" {system.yes}"
        notify("Installing what is missing. The window opens when that is done.", seconds=10)
    _as_admin(" ".join([program, *rest, *missing]))


def notify(text, seconds=0):
    """Shows a notification for some seconds, or until the user closes it. It works without the missing packages."""
    name = "org.freedesktop.Notifications"
    show = ["busctl", "--user", "call", name, f"/{name.replace('.', '/')}", name, "Notify", "susssasa{sv}i",
            APP_NAME, "0", "", APP_NAME, text, "0", "0", str(seconds * 1000)]

    # Nothing depends on this message, so go on without it
    with suppress(OSError):
        subprocess.run(show, capture_output=True, check=False)


def _this_system():
    """The entry in the list for this system, or None. CachyOS for example says that it is like Arch."""
    facts = platform.freedesktop_os_release()
    names = [facts["ID"], *facts.get("ID_LIKE", "").split()]
    return next((SYSTEMS[name] for name in names if name in SYSTEMS), None)


def _works(command):
    return subprocess.run(command.split(), capture_output=True, check=False).returncode == 0


def _as_admin(command):
    """Shows a command and runs it as the administrator. In a terminal sudo asks for the password, otherwise KDE."""
    print(f"\n    sudo {command}\n", flush=True)
    admin = "sudo" if sys.stdin.isatty() else "pkexec"
    try:
        subprocess.run([admin, *command.split()], check=True)
    except (OSError, subprocess.CalledProcessError):
        raise SetupProblem("This did not work. Run it yourself in a terminal, and then start the app again.\n\n"
                           f"sudo {command}") from None
