"""Asks KDE's portal for something. It is the way in which every app asks for the screen, the mouse or the keyboard."""
import secrets
from contextlib import suppress

from gi.repository import Gio, GLib

from .. import log
from ..dbus import call, wait_for

PORTAL = "org.freedesktop.portal.Desktop"
PATH = "/org/freedesktop/portal/desktop"

# These two parts of KDE do what the user has allowed. It is over when one of them crashes.
KDE = "org.kde.KWin", "org.freedesktop.impl.portal.desktop.kde"

# KEEP this one, or KDE asks for permission every single time
UNTIL_TAKEN_BACK = 2

# KDE answers within this many seconds when it knows us from last time
AT_ONCE = 2


class PermissionDenied(Exception):
    """The user does not want this. Either KDE's window got a no, or its icon in the bar got a click."""


class Session:
    """What KDE has allowed us, until close(), or until the user ends it with KDE's icon in the bar."""

    def __init__(self, bus, interface, wish, beat):
        """`interface` is a part of the portal, and `wish` says in an error message what KDE could not do.

        `beat` is called while we wait, and it can raise an error to give up.
        """
        self._bus = bus
        self._interface = f"org.freedesktop.portal.{interface}"
        self._wish, self._beat = wish, beat
        self.path = self.ask("CreateSession", "(a{sv})", session_handle_token=_token())["session_handle"]

        # KEEP looking at both. After a crash, KDE says nothing at all, or the same as after a click of the user.
        self.ended = self.crashed = False
        self._watching = bus.signal_subscribe(PORTAL, "org.freedesktop.portal.Session", "Closed", self.path, None,
                                              Gio.DBusSignalFlags.NONE, self._on_closed)
        self._guarding = [Gio.bus_watch_name_on_connection(bus, name, Gio.BusNameWatcherFlags.NONE, None,
                                                           self._on_crash) for name in KDE]

    def close(self):
        self._bus.signal_unsubscribe(self._watching)
        for guard in self._guarding:
            Gio.bus_unwatch_name(guard)
        if not self.ended:
            self._close(self.path, "org.freedesktop.portal.Session")

    def ask(self, method, signature, *arguments, when_open=None, **options):
        """Asks for one thing and returns the answer, which comes later as a signal.

        With `when_open`, KDE may show a window with a question. Then this waits long enough, and calls it meanwhile.
        """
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
            call(self._bus, PORTAL, PATH, self._interface, method, GLib.Variant(signature, (*arguments, options)),
                 10000)
            if not self._wait_for(answers, when_open):
                # This raises its own error when nobody needs the answer anymore
                self._beat()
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
            raise RuntimeError(f"KDE could not {self._wish} ({method}), see Problems in the README")
        return results

    def _wait_for(self, answers, when_open):
        """True when the answer is there."""
        with suppress(OSError):
            if wait_for(lambda: answers, AT_ONCE if when_open else 20, meanwhile=self._beat):
                return True

            # Now KDE's window is open. That also happens later, when the user has taken the permission back.
            if when_open:
                when_open()
                if wait_for(lambda: answers, 600, meanwhile=self._beat):
                    return True

        # KEEP this second chance, even when the app is stopping or the second laptop has left. KDE throws the old
        # permission away at the start, and the new one comes with the answer. Without it, KDE asks the user again.
        return wait_for(lambda: answers, 3, even_when_stopping=True)

    def _close(self, path, interface):
        with suppress(GLib.Error):
            call(self._bus, PORTAL, path, interface, "Close")

    def _on_closed(self, *_signal):
        self.ended = True

    def _on_crash(self, *_name):
        self.crashed = True


def _token():
    """A random name, so nobody can guess the names of our requests."""
    return "second" + secrets.token_hex(8)
