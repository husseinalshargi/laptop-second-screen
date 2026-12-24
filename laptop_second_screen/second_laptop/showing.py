"""One connection on the second laptop: shows the picture until something ends it."""
import os
import socket
import time
from contextlib import suppress

from gi.repository import Gio, GLib

from .. import APP_ID, APP_NAME, STOP, log
from ..dbus import call, handle_events
from ..files import recall
from ..kde import changes
from ..kde.screens import own_size
from ..network.link import EARLY, PROTOCOL
from ..status import ON, tell
from ..video import decoders
from ..video.pipeline import Gst, problem_with, start, stop

# This KDE service keeps the screen on, unlocked and awake
AWAKE = "org.freedesktop.ScreenSaver", "/org/freedesktop/ScreenSaver", "org.freedesktop.ScreenSaver"

# What GStreamer says when KDE or the user closes the picture's window
WINDOW_CLOSED = "Output window was closed"


def show(laptop, link, bus, able):
    """Shows the picture until something ends it, and returns the reason.

    `able` has a decoder for each kind of video. This takes out the ones that break right away.
    """
    if not changes.has_desktop():
        changes.make("second")

    # Tell the main laptop what we have. It answers with the kind of video it picked.
    # That can take long, because KDE may first ask its user for permission.
    link.send({"protocol": PROTOCOL, "name": socket.gethostname(), "screen": own_size(), "kinds": list(able)})
    # Version 0.1 does not tell its name.
    answer = link.next_message()
    kind = answer["kind"]
    laptop.meet(answer.get("name"))

    player, started = None, time.monotonic()
    try:
        # Every picture that arrives goes straight into the player
        player = start(decoders.show(able[kind]))
        entrance = player.get_by_name("in")
        link.on_picture = lambda data: entrance.push_buffer(Gst.Buffer.new_wrapped(data))

        # KEEP this after the lines above, or the first picture is lost and the screen stays black
        link.send({"ready": True})
        return _watch(link, bus, player)
    except (GLib.Error, RuntimeError):
        # It broke right away, so do not offer this kind of video again
        if time.monotonic() - started < EARLY:
            del able[kind]
        raise
    finally:
        stop(player)


def _watch(link, bus, player):
    """Watches over the connection, the player and KDE while the picture is shown."""
    showing, ticket = False, None

    # When KDE's window manager restarts, our window is gone, and nothing else tells us
    restarted = []
    watching = Gio.bus_watch_name_on_connection(bus, "org.kde.KWin", Gio.BusNameWatcherFlags.NONE,
                                                None, lambda *_: restarted.append(True))
    try:
        while not STOP.is_set():
            link.beat()
            handle_events()
            if restarted:
                return "KDE's window manager has restarted"
            if problem := problem_with(player):
                # The video itself is fine then, so show() must not give up this kind of video
                if problem == WINDOW_CLOSED:
                    return problem
                raise RuntimeError(problem)

            # The first picture is here
            if link.pictures and not showing:
                showing = True
                log("showing the second screen")
                tell(ON)
                ticket = _stay_awake(bus)
                _switch_desktop_once(bus)
            STOP.wait(0.2)
        return "stopped"
    finally:
        Gio.bus_unwatch_name(watching)
        if ticket:
            with suppress(GLib.Error):
                call(bus, *AWAKE, "UnInhibit", GLib.Variant("(u)", (ticket,)))


def _switch_desktop_once(bus):
    """Goes to the picture's desktop the first time after signing in. After that, it is up to the user."""
    # This folder is empty again after every sign-out
    flag = f"{os.environ['XDG_RUNTIME_DIR']}/{APP_ID}.shown"
    if os.path.exists(flag):
        return
    with open(flag, "w", encoding="ascii"):
        pass
    desktop = GLib.Variant("s", recall("desktop"))
    change = GLib.Variant("(ssv)", ("org.kde.KWin.VirtualDesktopManager", "current", desktop))
    try:
        call(bus, "org.kde.KWin", "/VirtualDesktopManager", "org.freedesktop.DBus.Properties", "Set", change)
    except GLib.Error as error:
        log("could not switch to the picture's desktop:", error.message)


def _stay_awake(bus):
    """Keeps this screen on. Returns a ticket that ends it, or None."""
    reason = GLib.Variant("(ss)", (APP_NAME, "In use as a second screen"))
    try:
        return call(bus, *AWAKE, "Inhibit", reason)[0]
    except GLib.Error as error:
        log("could not keep the screen on:", error.message)
        return None
