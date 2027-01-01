"""The extra KDE screen on the main laptop. KDE creates it through the same portal that apps use to share a screen."""
import os
import select
import socket

from gi.repository import GLib

from ..dbus import handle_events, wait_for
from ..kde import screens
from ..status import ASKING, tell
from .hand import Hand
from .portal import UNTIL_TAKEN_BACK, Session

# The portal wants numbers for these choices
NEW_SCREEN = 4
# KEEP this one, or the mouse is invisible on the second laptop
POINTER_IN_PICTURE = 2


class ExtraScreen:
    """An extra KDE screen. From open() on, it stays until close(), or until the user stops sharing in KDE's tray."""

    def __init__(self, laptop, bus):
        self._laptop = laptop
        self._bus = bus
        self._session = self._pipewire = self._hand = None
        self.size = self.node = None

    def is_open(self):
        return self._session is not None

    def open(self, size, link):
        """Creates the screen. After a break in the connection it is still there, and then this does nothing."""
        if self.is_open() and size == self.size:
            return
        self._create(size, link)
        if screens.turn_own_on():
            # KEEP starting once more. KDE has moved all windows to the extra screen, and it only puts them back when
            # that one goes away. The second time, KDE knows that both stay on.
            self._create(size, link)

    def _create(self, size, link):
        self.close()

        # KEEP waiting until KDE has taken the old one away. Otherwise it gives the new one another name, and arrange()
        # does not find it.
        wait_for(lambda: screens.is_gone(self._laptop.id), 5, meanwhile=link.beat)
        self.size = size
        self._session = Session(self._bus, "ScreenCast", "make the extra screen", link.beat)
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
        self._session.ask("SelectSources", "(oa{sv})", self._session.path, **wanted)

        # The first time, KDE shows its permission window here
        answer = self._session.ask("Start", "(osa{sv})", self._session.path, "", when_open=lambda: tell(ASKING))
        self.node = answer["streams"][0][0]

        # KEEP saving this every time. KDE may give a new one at each start, and then the old one stops working.
        self._laptop.remember("permission", answer.get("restore_token", ""))
        self._pipewire = _line_to_pipewire()

    def hand(self, wanted):
        """What clicks and types on this screen for the user of the second laptop, or None when that is not wanted.

        It stays during a break in the connection, because KDE tells the user about every new one.
        """
        if self._hand and not (wanted and self._hand.works()):
            self._hand.close()
            self._hand = None
        if wanted and not self._hand:
            self._hand = Hand(self._laptop)
        return self._hand

    def has_ended(self):
        """True when the user has stopped sharing in KDE."""
        # KEEP this order. The first part also lets in what KDE has to say.
        return not self.has_crashed() and self.is_open() and self._session.ended

    def has_crashed(self):
        """True when a part of KDE or PipeWire is gone. The last picture would stay for ever then."""
        handle_events()
        return self.is_open() and (self._session.crashed or self._pipewire_is_gone())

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
        self.hand(False)
        if self._pipewire:
            self._pipewire.close()
        self._session.close()
        self._session = self._pipewire = None


def _line_to_pipewire():
    """An open line to PipeWire, which brings the pictures. Nobody uses it, but it breaks when PipeWire crashes."""
    line = socket.socket(socket.AF_UNIX)
    try:
        line.connect(f"{os.environ['XDG_RUNTIME_DIR']}/pipewire-0")
    except OSError:
        raise RuntimeError("PipeWire does not answer") from None
    return line
