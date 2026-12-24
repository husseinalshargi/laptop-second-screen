"""The extra KDE screen on the main laptop. KDE creates it through the same portal that apps use to share a screen."""
import os
import secrets
from contextlib import suppress

from gi.repository import Gio, GLib

from ..dbus import call, handle_events, wait_for

PORTAL = "org.freedesktop.portal.Desktop"
PATH = "/org/freedesktop/portal/desktop"
SCREENCAST = "org.freedesktop.portal.ScreenCast"

# The portal wants numbers for these choices
NEW_SCREEN = 4
# KEEP this one, or the mouse is invisible on the second laptop
POINTER_IN_PICTURE = 2
# KEEP this one, or KDE asks for permission every single time
UNTIL_TAKEN_BACK = 2


class PermissionDenied(Exception):
    """The user said no in KDE's window."""


class ExtraScreen:
    """An extra KDE screen. It stays until close(), or until the user stops sharing in KDE's tray."""

    def __init__(self, laptop, bus, link):
        self._laptop = laptop
        self._bus = bus
        self._link = link
        self._ended = False
        self.fd = -1

        # Open a session, and notice when the user ends it from KDE's tray icon
        self._session = self._ask("CreateSession", "(a{sv})", session_handle_token=_token())["session_handle"]
        self._watching = bus.signal_subscribe(PORTAL, "org.freedesktop.portal.Session", "Closed", self._session,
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

        # The first time, KDE shows its permission window here. The user may need a while.
        answer = self._ask("Start", "(osa{sv})", self._session, "", seconds=600)
        self.node = answer["streams"][0][0]

        # KEEP saving this every time. KDE may give a new one at each start, and then the old one stops working.
        self._laptop.remember("permission", answer.get("restore_token", ""))

        # Get the connection that the pictures come from
        reply, files = self._bus.call_with_unix_fd_list_sync(
            PORTAL, PATH, SCREENCAST, "OpenPipeWireRemote", GLib.Variant("(oa{sv})", (self._session, {})),
            GLib.VariantType("(h)"), Gio.DBusCallFlags.NONE, 5000, None, None)
        self.fd = files.get(reply.unpack()[0])

    def has_ended(self):
        """True when the user has stopped sharing."""
        handle_events()
        return self._ended

    def close(self):
        self._bus.signal_unsubscribe(self._watching)
        if not self._ended:
            self._close(self._session, "org.freedesktop.portal.Session")
        if self.fd >= 0:
            os.close(self.fd)
            self.fd = -1

    def _ask(self, method, signature, *arguments, seconds=20, **options):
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
            if not self._wait_for(answers, seconds):
                # This raises its own error when the second laptop has left meanwhile
                self._link.beat()
                raise RuntimeError(f"KDE did not answer ({method})")
        except BaseException:
            # Take KDE's window away if it is still open
            self._close(request, "org.freedesktop.portal.Request")
            raise
        finally:
            self._bus.signal_unsubscribe(listening)

        code, results = answers[0]
        if code == 1:
            raise PermissionDenied
        if code:
            raise RuntimeError(f"KDE could not do this ({method})")
        return results

    def _wait_for(self, answers, seconds):
        """True when the answer is there."""
        # Keep the connection to the second laptop alive while the user decides
        with suppress(OSError):
            if wait_for(lambda: answers, seconds, meanwhile=self._link.beat):
                return True

        # KEEP this second chance, even when the app is stopping or the second laptop has left. KDE throws the old
        # permission away at the start, and the new one comes with the answer. Without it, KDE asks the user again.
        return wait_for(lambda: answers, 3, even_when_stopping=True)

    def _close(self, path, interface):
        with suppress(GLib.Error):
            call(self._bus, PORTAL, path, interface, "Close")

    def _on_closed(self, *_signal):
        self._ended = True


def _token():
    """A random name, so nobody can guess the names of our requests."""
    return "second" + secrets.token_hex(8)
