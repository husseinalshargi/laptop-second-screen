"""What the app changes in KDE's settings, and how it takes that back."""
import json
import subprocess

from gi.repository import GLib

from .. import APP_ID, APP_NAME
from ..dbus import call, kde_version, session_bus
from ..files import forget, recall, remember

DESKTOPS = "org.kde.KWin.VirtualDesktopManager"

# KDE thinks that we share the screen, and would keep Do Not Disturb on all day
ON_MAIN_LAPTOP = [("plasmanotifyrc", "DoNotDisturb", "WhenScreenSharing", "false")]

# Hide this laptop's own mouse pointer when it does not move for 5 seconds, so it is not in the way
ON_SECOND_LAPTOP = [
    ("kwinrc", "Plugins", "hidecursorEnabled", "true"),
    ("kwinrc", "Effect-hidecursor", "InactivityDuration", "5"),
    ("kwinrc", "Effect-hidecursor", "HideOnTyping", "false"),
]


def has_desktop():
    """False when the user has deleted the desktop for the picture. The picture would then cover all the others."""
    return recall("desktop") in _desktop_ids()


def make(role):
    """Changes the settings for this role. It is fine to do this again."""
    if role == "main":
        changes = ON_MAIN_LAPTOP
    else:
        _create_desktop()
        changes = ON_SECOND_LAPTOP + _window_rule()

    # Remember what was there before the first change, so take_back() can restore it
    if not recall("before"):
        before = [(file, group, key, _read(file, group, key)) for file, group, key, _value in changes]
        remember("before", json.dumps(before))
    for change in changes:
        _write(*change)
    if role == "second":
        _list_window_rule(True)
        _reload_kwin("loadEffect")


def take_back(role):
    """Puts everything back as it was before make()."""
    for file, group, key, old in json.loads(recall("before") or "[]"):
        _write(file, group, key, old or "--delete")
    forget("before")
    if role == "second":
        _list_window_rule(False)
        if has_desktop():
            _desktops("removeDesktop", GLib.Variant("(s)", (recall("desktop"),)))
        forget("desktop")
        _reload_kwin("unloadEffect")


def _window_rule():
    """Keeps the picture on its own desktop, full screen and out of the task bar."""
    wanted = {
        "desktops": recall("desktop"),
        "fullscreen": "true",
        # KEEP this. Otherwise KDE jumps to the picture every time the main laptop connects.
        "acceptfocus": "false",
        # KEEP this. Otherwise KDE's panel covers a part of the picture.
        "layer": "fullscreen",
        "skiptaskbar": "true",
        "skipswitcher": "true",
        # KEEP this true. When the user signs out, KDE waits for minutes for a window that it cannot close.
        "closeable": "true",
    }

    # In KDE's rules, the number 2 means "always"
    always = {f"{name}rule": "2" for name in wanted}
    rule = {"Description": APP_NAME, "wmclass": APP_ID, "wmclassmatch": "1", **wanted, **always}
    return [("kwinrulesrc", APP_ID, key, value) for key, value in rule.items()]


def _list_window_rule(wanted):
    """Before version 6.8, KDE only reads the window rules that are on a list.

    KEEP this away from newer versions. They delete every rule that is not on the list, even the user's own.
    """
    if kde_version() >= (6, 8):
        return
    names = [name for name in _read("kwinrulesrc", "General", "rules").split(",") if name and name != APP_ID]
    if wanted:
        names.append(APP_ID)
    _write("kwinrulesrc", "General", "rules", ",".join(names))
    _write("kwinrulesrc", "General", "count", str(len(names)))


def _create_desktop():
    """Adds a virtual desktop for the picture, unless there is one already."""
    if has_desktop():
        return
    before = _desktop_ids()
    _desktops("createDesktop", GLib.Variant("(us)", (len(before), "Second screen")))
    remember("desktop", next(desktop for desktop in _desktop_ids() if desktop not in before))


def _desktop_ids():
    question = GLib.Variant("(ss)", (DESKTOPS, "desktops"))
    return [desktop[1] for desktop in _desktops("Get", question, "org.freedesktop.DBus.Properties")[0]]


def _desktops(method, arguments, interface=DESKTOPS):
    return call(session_bus(), "org.kde.KWin", "/VirtualDesktopManager", interface, method, arguments)


def _read(file, group, key):
    command = ["kreadconfig6", "--file", file, "--group", group, "--key", key]
    return subprocess.run(command, capture_output=True, text=True, check=True).stdout.strip()


def _write(file, group, key, value):
    subprocess.run(["kwriteconfig6", "--notify", "--file", file, "--group", group, "--key", key, value], check=True)


def _reload_kwin(effect_command):
    """Makes KWin, KDE's window manager, read its settings again."""
    effect = GLib.Variant("(s)", ("hidecursor",))
    call(session_bus(), "org.kde.KWin", "/KWin", "org.kde.KWin", "reconfigure")
    call(session_bus(), "org.kde.KWin", "/Effects", "org.kde.kwin.Effects", effect_command, effect)
