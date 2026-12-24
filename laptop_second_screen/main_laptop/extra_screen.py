"""The extra KDE screen on the main laptop. KDE creates it through the same portal that apps use to share a screen."""
import os
import secrets
import select
import socket
from contextlib import suppress

from gi.repository import Gio, GLib

from .. import log
from ..dbus import call, handle_events, wait_for
from ..status import ASKING, tell

# These two parts of KDE make the extra screen. It is gone when one of them crashes.
KDE = "org.kde.KWin", "org.freedesktop.impl.portal.desktop.kde"

PORTAL = "org.freedesktop.portal.Desktop"
PATH = "/org/freedesktop/portal/desktop"
SCREENCAST = "org.freedesktop.portal.ScreenCast"

# The portal wants numbers for these choices
NEW_SCREEN = 4
# KEEP this one, or the mouse is invisible on the second laptop
POINTER_IN_PICTURE = 2
# KEEP this one, or KDE asks for permission every single time
UNTIL_TAKEN_BACK = 2

# KDE answers within this many seconds when it knows us from last time
AT_ONCE = 2


class PermissionDenied(Exception):
    """The user does not want to share. Either KDE's window got a no, or its icon in the bar got a click."""


class ExtraScreen:
    """An extra KDE screen. From open() on, it stays until close(), or until the user stops sharing in KDE's tray."""

    def __init__(self, laptop, bus):
        self._laptop = laptop
        self._bus = bus
        self._link = self._session = None
        self._ended = self._crashed = False
        self._watching, self._guarding = 0, []
        self._pipewire = None
        self.size = self.node = None

    def is_open(self):
        return self._session is not None

    def open(self, size, link):
        """Creates the screen. After a break in the connection it is still there, and then this does nothing."""
        if self.is_open() and size == self.size:
            return
        self.close()

        # Open a session, and notice when the user ends it from KDE's tray icon
        self.size, self._link = size, link
        session = self._ask("CreateSession", "(a{sv})", session_handle_token=_token())["session_handle"]
        self._session = session
        self._watching = self._bus.signal_subscribe(PORTAL, "org.freedesktop.portal.Session", "Closed", session,
                                                    None, Gio.DBusSignalFlags.NONE, self._on_closed)
        try:
            self._start()
        except BaseException:
            self.close()
            raise

    def _start(self):
        # Say what we want, and show the permission from last time
        wanted = {"types": GLib.Variant("u", NEW_SCREEN),
                  "cursor_mode": GLib.Variant("u", POINTER_IN_PICTURE),
                  "persist_mode": GLib.Variant("u", UNTIL_TAKEN_BACK)}
        if permission := self._laptop.recall("permission"):
            wanted["restore_token"] = permission
        self._ask("SelectSources", "(oa{sv})", self._session, **wanted)

        # The first time, KDE shows its permission window here
        answer = self._ask("Start", "(osa{sv})", self._session, "", asks_user=True)
        self.node = answer["streams"][0][0]

        # KEEP saving this every time. KDE may give a new one at each start, and then the old one stops working.
        self._laptop.remember("permission", answer.get("restore_token", ""))

        # KEEP this. After a crash, nobody says that the screen is gone, and the last picture would stay for ever.
        self._guarding = [Gio.bus_watch_name_on_connection(self._bus, name, Gio.BusNameWatcherFlags.NONE, None,
                                                           self._on_crash) for name in KDE]
        self._pipewire = _line_to_pipewire()

    def has_ended(self):
        """True when the user has stopped sharing in KDE."""
        # KEEP this order. The first part also lets in what KDE has to say.
        return not self.has_crashed() and self._ended

    def has_crashed(self):
        """True when a part of KDE or PipeWire is gone. KDE then says that the screen has ended, too."""
        handle_events()
        return self._crashed or self._pipewire_is_gone()

    def _pipewire_is_gone(self):
        """True when nobody is at the other end of our line anymore."""
        if not self._pipewire:
            return False
        line = select.poll()

        # Without a wish, it only tells when the line is broken
        line.register(self._pipewire, 0)
        return bool(line.poll(0))

    def close(self):
        if not self.is_open():
            return
        self._bus.signal_unsubscribe(self._watching)
        for guard in self._guarding:
            Gio.bus_unwatch_name(guard)
        if self._pipewire:
            self._pipewire.close()
        if not self._ended:
            self._close(self._session, "org.freedesktop.portal.Session")
        self._session, self._pipewire, self._guarding = None, None, []
        self._ended = self._crashed = False

    def _ask(self, method, signature, *arguments, asks_user=False, **options):
        """Asks the portal for one thing and returns the answer, which comes later as a signal."""
        token = _token()
        sender = self._bus.get_unique_name()[1:].replace(".", "_")
        request = f"{PATH}/request/{sender}/{token}"

        # Plain texts still need their D-Bus type
        options = {name: value if isinstance(value, GLib.Variant) else GLib.Variant("s", value)
                   for name, value in {**options, "handle_token": token}.items()}

        # KEEP listening before asking, or a fast answer is missed
        answers = []
        listening = self._bus.signal_subscribe(PORTAL, "org.freedesktop.portal.Request", "Response", request, None,
                                               Gio.DBusSignalFlags.NONE,
                                               lambda *signal: answers.append(signal[5].unpack()))
        try:
            call(self._bus, PORTAL, PATH, SCREENCAST, method, GLib.Variant(signature, (*arguments, options)), 10000)
            if not self._wait_for(answers, asks_user):
                # This raises its own error when the second laptop has left meanwhile
                self._link.beat()
                raise RuntimeError(f"KDE did not answer ({method})")
        except BaseException as error:
            # Take KDE's window away if it is still open
            self._close(request, "org.freedesktop.portal.Request")
            if isinstance(error, GLib.Error):
                log(f"{method}: {error.message}")
                raise RuntimeError(f"KDE did not answer ({method})") from None
            raise
        finally:
            self._bus.signal_unsubscribe(listening)

        code, results = answers[0]
        if code == 1:
            raise PermissionDenied
        if code:
            raise RuntimeError(f"KDE could not make the extra screen ({method}), see Problems in the README")
        return results

    def _wait_for(self, answers, asks_user):
        """True when the answer is there."""
        # Keep the connection to the second laptop alive meanwhile
        with suppress(OSError):
            if wait_for(lambda: answers, AT_ONCE if asks_user else 20, meanwhile=self._link.beat):
                return True

            # Now KDE's window is open. That also happens later, when the user has taken the permission back.
            if asks_user:
                tell(ASKING)
                if wait_for(lambda: answers, 600, meanwhile=self._link.beat):
                    return True

        # KEEP this second chance, even when the app is stopping or the second laptop has left. KDE throws the old
        # permission away at the start, and the new one comes with the answer. Without it, KDE asks the user again.
        return wait_for(lambda: answers, 3, even_when_stopping=True)

    def _close(self, path, interface):
        with suppress(GLib.Error):
            call(self._bus, PORTAL, path, interface, "Close")

    def _on_closed(self, *_signal):
        self._ended = True

    def _on_crash(self, *_name):
        self._crashed = True


def _line_to_pipewire():
    """An open line to PipeWire, which brings the pictures. Nobody uses it, but it breaks when PipeWire crashes."""
    line = socket.socket(socket.AF_UNIX)
    try:
        line.connect(f"{os.environ['XDG_RUNTIME_DIR']}/pipewire-0")
    except OSError:
        raise RuntimeError("PipeWire does not answer") from None
    return line


def _token():
    """A random name, so nobody can guess the names of our requests."""
    return "second" + secrets.token_hex(8)
