"""One connection on the second laptop: shows the picture until something ends it."""
import os
import socket
import time

from gi.repository import Gio, GLib

from .. import APP_ID, STOP, log
from ..dbus import call, handle_events
from ..files import recall
from ..kde import changes, windows
from ..kde.screens import own_screen
from ..network.link import EARLY, PROTOCOL
from ..status import ON, tell
from ..video import decoders
from ..video.pipeline import Gst, has_picture, problem_with, start, stop
from .ears import Ears

# What GStreamer says when KDE or the user closes the picture's window
WINDOW_CLOSED = "Output window was closed"


def show(laptop, link, bus, able, picture):
    """Shows the picture until something ends it, and returns the reason. The last picture stays on the screen.

    `able` has a decoder for each kind of video. This takes out the ones that break right away.
    """
    if not changes.has_desktop():
        changes.make("second")

    # Tell the main laptop what we have. It answers with the kind of video it picked.
    # That can take long, because KDE may first ask its user for permission.
    screen, size, window = own_screen()
    link.send({"protocol": PROTOCOL, "name": socket.gethostname(), "screen": size, "kinds": list(able)})
    # Version 0.1 does not tell its name.
    answer = link.next_message(meanwhile=picture.look_after)
    kind = answer["kind"]
    laptop.meet(answer.get("name"))

    # The user of the main laptop decides if this laptop may click and type there. Version 1.0 does not know that.
    ears = _listen(link, window, answer["size"]) if answer.get("control") else None
    player, started = None, time.monotonic()
    try:
        # Every picture that arrives goes straight into the player
        player = start(decoders.show(able[kind], screen), before=ears.lend_line if ears else lambda player: None)
        entrance = player.get_by_name("in")
        link.on_picture = lambda data: entrance.push_buffer(Gst.Buffer.new_wrapped(data))

        # KEEP this after the lines above, or the first picture is lost and the screen stays black
        link.send({"ready": True})
        return _watch(link, bus, player, ears, picture)
    except (GLib.Error, RuntimeError):
        # It broke right away, so do not offer this kind of video again
        if time.monotonic() - started < EARLY:
            del able[kind]
        raise
    finally:
        if ears:
            ears.give_mouse_back()

        # The last picture stays, but KDE would jump to the next one
        changes.let_type(False)
        if not picture.comes_from(player):
            stop(player)
            if ears:
                ears.close()


def _listen(link, window, picture):
    """Returns the ears for the mouse and the keyboard, or None. The picture is more important than they are."""
    try:
        return Ears(link, window, picture)
    except (RuntimeError, ValueError, TypeError) as error:
        log("this laptop cannot click on the main one:", error)
        return None


def _watch(link, bus, player, ears, picture):
    """Watches over the connection, the player and KDE while the picture is shown."""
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
            if ears and not ears.works():
                return "KDE has closed the line of the picture"
            if problem := problem_with(player):
                # The video itself is fine then, so show() must not give up this kind of video
                if problem == WINDOW_CLOSED:
                    return problem
                raise RuntimeError(problem)

            # Until the new player shows something, the picture is still the one from before the break
            if picture.comes_from(player):
                pass
            elif has_picture(player, "screen"):
                picture.take(player, ears)
                changes.let_type(ears is not None)
                windows.keep_visible(bus)
                log("showing the second screen")
                tell(ON)
                _switch_desktop_once(bus)
            else:
                picture.look_after()
            STOP.wait(0.2)
        return "stopped"
    finally:
        Gio.bus_unwatch_name(watching)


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
