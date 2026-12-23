"""The packages that the app needs on each system, and how it installs the missing ones.

KEEP this file free of everything that needs these packages. It runs before they are there.
"""
import os
import platform
import subprocess
import sys
from collections import namedtuple

from ..settings import SetupProblem

# has: this command fails when a package is not there
# add: this command installs packages
System = namedtuple("System", "has add packages")

# The names are the ones in /etc/os-release. After a change, look at the check on GitHub. It tries all of them for real.
SYSTEMS = {
    "arch": System("pacman --deptest", "pacman --sync --needed", [
        "python-gobject", "gst-plugin-pipewire", "gst-plugin-va", "gst-plugins-bad", "avahi",
    ]),
    "debian": System("dpkg-query --show", "apt-get install", [
        "python3-gi", "gir1.2-gst-plugins-base-1.0", "gstreamer1.0-pipewire", "gstreamer1.0-plugins-bad",
        "gstreamer1.0-plugins-ugly", "gstreamer1.0-libav", "avahi-daemon",
    ]),
    "fedora": System("rpm --query", "dnf install", [
        "python3-gobject", "pipewire-gstreamer", "gstreamer1-plugins-bad-free", "gstreamer1-plugin-openh264",
        "openh264", "avahi",
    ]),
    # openSUSE puts the version of Python into the name, for example python313-gobject
    "suse": System("rpm --query", "zypper install", [
        f"python3{sys.version_info.minor}-gobject", "typelib-1_0-Gst-1_0", "typelib-1_0-GstApp-1_0",
        "gstreamer-plugin-pipewire", "gstreamer-plugins-bad", "avahi",
    ]),
}


def prepare():
    """Gets the system ready for the app. It only asks for the password when something is missing."""
    # Started with sudo, the app would set up the administrator's desktop and not the user's
    if os.geteuid() == 0:
        raise SetupProblem("Start this without sudo. It asks for the password when it needs it.")

    install_missing()
    check()

    # Avahi finds the other laptop. Not every system starts it by itself.
    if not _works("systemctl is-active avahi-daemon"):
        print("Turning on Avahi, which finds the other laptop. This needs your password.")
        _as_admin("systemctl enable --now avahi-daemon")


def install_missing():
    """Installs the packages that are not there yet."""
    system = _this_system()
    if not system:
        print("The app does not know this system, so it cannot install packages here. It needs PyGObject, Avahi, "
              "and GStreamer with the plugins for PipeWire and VA and the ones called bad.")
        return

    missing = [package for package in system.packages if not _works(f"{system.has} {package}")]
    if missing:
        print("Installing what is missing. This needs your password.")
        _as_admin(" ".join([system.add, *missing]))


def check():
    """Raises SetupProblem when Python cannot load what the app is built on."""
    try:
        import gi
        gi.require_version("GstApp", "1.0")
    except (ImportError, ValueError):
        raise SetupProblem('PyGObject or GStreamer is missing, run this app with the word "install"') from None


def _this_system():
    """The entry in the list for this system, or None. CachyOS for example says that it is like Arch."""
    facts = platform.freedesktop_os_release()
    names = [facts["ID"], *facts.get("ID_LIKE", "").split()]
    return next((SYSTEMS[name] for name in names if name in SYSTEMS), None)


def _works(command):
    return subprocess.run(command.split(), capture_output=True, check=False).returncode == 0


def _as_admin(command):
    """Shows a command and runs it as the administrator."""
    print(f"\n    sudo {command}\n", flush=True)
    try:
        subprocess.run(["sudo", *command.split()], check=True)
    except (OSError, subprocess.CalledProcessError):
        raise SetupProblem("That did not work. Run the command above yourself, and then start this again.") from None
