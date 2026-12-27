"""What the app reads and changes in KDE's settings, and how it takes that back."""
import json
import subprocess
from contextlib import suppress

from gi.repository import GLib

from .. import APP_ID, APP_NAME
from ..dbus import call, kde_version, session_bus
from ..files import forget, recall, remember
from . import windows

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
    """Changes the settings that a "main" or a "second" laptop needs. It is fine to do this again."""
    if role == "main":
        changes = ON_MAIN_LAPTOP
    else:
        _create_desktop()
        changes = ON_SECOND_LAPTOP + _window_rule()

    # Remember what was there before the first change, so take_back() can restore it.
    # A new version of the app may change more than the last one, so add what is not on the list yet.
    before = json.loads(recall(f"before-{role}") or "[]")
    known = [place for *place, _old in before]
    before += [[*place, _read(*place)] for *place, _new in changes if place not in known]
    remember(f"before-{role}", json.dumps(before))
    for change in changes:
        _write(*change)
    if role == "second":
        # Until version 1.1.1, the picture was above everything
        for key in "layer", "layerrule":
            _write("kwinrulesrc", APP_ID, key, "--delete")
        forget("may-type")
        _list_window_rule(True)
        _reload_kwin("loadEffect")


def let_type(allowed):
    """If the picture may have the keyboard, so that its user can type on the main laptop.

    KEEP this away from a picture that is not on the screen yet. KDE jumps to every new window that may have the
    keyboard. And it needs a moment to read the rule again.
    """
    if (recall("may-type") == "yes") == allowed:
        return
    remember("may-type", "yes" if allowed else "no")
    _write("kwinrulesrc", APP_ID, "acceptfocus", "true" if allowed else "false")

    # After a crash, it reads this anyway as soon as it is back
    with suppress(GLib.Error):
        _reconfigure()


def take_back(role):
    """Puts everything back as it was before make()."""
    before = recall(f"before-{role}")
    if not before:
        return
    for file, group, key, old in json.loads(before):
        _write(file, group, key, old or "--delete")
    forget(f"before-{role}")
    if role == "second":
        windows.let_go(session_bus())
        _list_window_rule(False)
        if has_desktop():
            _desktops("removeDesktop", GLib.Variant("(s)", (recall("desktop"),)))
        forget("desktop")
        _reload_kwin("unloadEffect")


def toggle_keys():
    """The keys that turn the second screens on and off. People can change them in System Settings."""
    place = "--group", "services", "--group", f"{APP_ID}.desktop", "--key", "toggle"
    command = ["kreadconfig6", "--file", "kglobalshortcutsrc", *place, "--default", "Meta+Shift+P"]
    keys = subprocess.run(command, capture_output=True, text=True, check=False).stdout

    # KDE puts a tab between two shortcuts for the same thing, and "none" when there is no shortcut
    return keys.split("\t")[0].strip().removeprefix("none")


def _window_rule():
    """Keeps the picture on its own desktop, full screen and out of the task bar."""
    wanted = {
        "desktops": recall("desktop"),
        "fullscreen": "true",
        # KEEP this. Otherwise KDE jumps to the picture every time the main laptop connects.
        "acceptfocus": "false",
        # KEEP this. Otherwise KDE's panel covers a part of the picture. And do not put the picture any higher, or it
        # covers KDE's start menu and the search, too.
        "above": "true",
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


def _reconfigure():
    """Makes KWin, KDE's window manager, read its settings again."""
    call(session_bus(), "org.kde.KWin", "/KWin", "org.kde.KWin", "reconfigure")


def _reload_kwin(effect_command):
    """The same, and it also starts or stops the effect."""
    effect = GLib.Variant("(s)", ("hidecursor",))
    _reconfigure()
    call(session_bus(), "org.kde.KWin", "/Effects", "org.kde.kwin.Effects", effect_command, effect)
