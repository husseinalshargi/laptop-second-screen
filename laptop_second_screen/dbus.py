"""Small helpers to talk to KDE and other services over D-Bus."""
import re
import time
from contextlib import suppress

from gi.repository import Gio, GLib

from . import APP_ID, APP_NAME, STOP


def session_bus():
    return Gio.bus_get_sync(Gio.BusType.SESSION)


def call(bus, service, path, interface, method, arguments=None, timeout=3000):
    """Makes one D-Bus call and returns the answer. Raises GLib.Error if it fails."""
    flags = Gio.DBusCallFlags.NONE
    return bus.call_sync(service, path, interface, method, arguments, None, flags, timeout, None).unpack()


def handle_events():
    """Lets signals in that have arrived. Without this, nobody would notice them."""
    context = GLib.MainContext.ref_thread_default()
    while context.iteration(False):
        pass


def wait_for(ready, seconds, meanwhile=lambda: None, even_when_stopping=False):
    """Handles signals until ready() is true. Returns False when it takes too long."""
    context = GLib.MainContext.ref_thread_default()
    end = time.monotonic() + seconds

    # Wake up four times a second, even when no signal comes
    timer = GLib.timeout_source_new(250)
    timer.set_callback(lambda *_: True)
    timer.attach(context)
    try:
        while not ready():
            if (STOP.is_set() and not even_when_stopping) or time.monotonic() > end:
                return False
            meanwhile()
            context.iteration(True)
        return True
    finally:
        timer.destroy()


def notify(title, text):
    """Shows a KDE notification for five seconds."""
    # The text may come from the other laptop, and KDE would show links and pictures in it
    text = GLib.markup_escape_text(text)
    hints = {"desktop-entry": GLib.Variant("s", APP_ID)}
    message = GLib.Variant("(susssasa{sv}i)", (APP_NAME, 0, APP_ID, title, text, [], hints, 5000))
    # While KDE's desktop is starting again, nobody can show it
    with suppress(GLib.Error):
        call(session_bus(), "org.freedesktop.Notifications", "/org/freedesktop/Notifications",
             "org.freedesktop.Notifications", "Notify", message)


def kde_version():
    """The version of KDE that is running now, for example (6, 8)."""
    text = call(session_bus(), "org.kde.KWin", "/KWin", "org.kde.KWin", "supportInformation")[0]
    found = re.search(r"KWin version: (\d+)\.(\d+)", text)

    # A KDE that says it in another way is surely a newer one
    return (int(found[1]), int(found[2])) if found else (99, 0)
