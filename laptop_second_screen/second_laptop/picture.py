"""The window with the picture on the second laptop. After a break, the last picture stays in it for a while."""
import math
import time
from contextlib import suppress

from gi.repository import GLib

from .. import APP_NAME, log
from ..dbus import call
from ..kde import screens
from ..network.link import PATIENCE
from ..status import WAITING, tell
from ..video.pipeline import problem_with, stop

# This KDE service keeps the screen on, unlocked and awake
AWAKE = "org.freedesktop.ScreenSaver", "/org/freedesktop/ScreenSaver", "org.freedesktop.ScreenSaver"


class Picture:
    """Every connection has its own player, and every player makes its own window."""

    def __init__(self, bus):
        self._bus = bus
        self._player = self._ticket = None
        self._too_late = math.inf

    def comes_from(self, player):
        return player is self._player

    def take(self, player):
        """This player shows its first picture now, so the one from before the break can go."""
        stop(self._player)
        self._player, self._too_late = player, math.inf
        self._ticket = self._ticket or _stay_awake(self._bus)

    def wait(self):
        """The connection broke. The last picture stays, because the main laptop is often back in a moment."""
        self._too_late = min(self._too_late, time.monotonic() + PATIENCE)

    def look_after(self):
        """Takes an old picture away when nothing new came in time, or when the user or KDE has closed its window.

        KEEP calling this wherever the app waits. KDE cannot sign out as long as our window is there.
        """
        if time.monotonic() > self._too_late or (self._player and problem_with(self._player)):
            log("the main laptop did not come back, or somebody has closed the picture")
            self.close()
            tell(WAITING)

    def close(self):
        stop(self._player)
        self._player, self._too_late = None, math.inf
        if self._ticket:
            with suppress(GLib.Error):
                call(self._bus, *AWAKE, "UnInhibit", GLib.Variant("(u)", (self._ticket,)))
            self._ticket = None


def _stay_awake(bus):
    """Turns this screen on, and keeps it on. Returns a ticket that ends it, or None."""
    # Without a picture for some minutes, KDE has turned it off
    screens.turn_on()
    reason = GLib.Variant("(ss)", (APP_NAME, "In use as a second screen"))
    try:
        return call(bus, *AWAKE, "Inhibit", reason)[0]
    except GLib.Error as error:
        log("could not keep the screen on:", error.message)
        return None
