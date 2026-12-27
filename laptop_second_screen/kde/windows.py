"""Keeps the user's own windows visible on the second laptop. The work happens inside KWin, in windows.js."""
import os

from gi.repository import GLib

from .. import APP_ID, log
from ..dbus import call

# KWin knows our script by this name
NAME = f"{APP_ID}.windows"


def keep_visible(bus):
    """KEEP calling this for every new picture. After a crash, KWin has forgotten the script."""
    try:
        let_go(bus)
        _tell_kwin(bus, "loadScript", f"{os.path.dirname(os.path.abspath(__file__))}/windows.js", NAME)
        _tell_kwin(bus, "start")
    except GLib.Error as error:
        log("a new window can hide behind the picture:", error.message)


def let_go(bus):
    """Takes the script out of KWin again. It is fine when there is none."""
    _tell_kwin(bus, "unloadScript", NAME)


def _tell_kwin(bus, method, *texts):
    words = GLib.Variant(f"({'s' * len(texts)})", texts) if texts else None
    call(bus, "org.kde.KWin", "/Scripting", "org.kde.kwin.Scripting", method, words)
