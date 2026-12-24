"""The service on the second laptop. It waits for the main laptop and shows its picture."""
import time

from gi.repository import GLib

from .. import APP_ID, STOP, log
from ..dbus import session_bus
from ..network.finder import PORT, announce
from ..settings import SetupProblem
from ..status import BREAK, FOUND, WAITING, tell
from ..video import decoders, pipeline
from .door import Door
from .picture import Picture
from .showing import show

# Seconds between two announcements on the network
ANNOUNCE_EVERY = 60


def run(laptop):
    """Waits for the main laptop and shows its picture, again and again, until the service is stopped."""
    pipeline.prepare()
    bus = session_bus()

    # KEEP this. The window gets this name, and the window rule in kde/changes.py looks for it.
    GLib.set_prgname(APP_ID)

    try:
        door = Door(laptop)
    except OSError:
        # KEEP this kind of error. Then systemd tries it again, and it works as soon as the port is free.
        raise RuntimeError(f"Port {PORT} is in use. Maybe another user is still signed in "
                           "and has this app too.") from None
    picture, able = Picture(bus), {}
    announcement, next_time = None, 0
    log("waiting for the main laptop")
    tell(WAITING)
    while not STOP.is_set():
        # KEEP repeating this. Other laptops forget the announcement when the network service restarts.
        if time.monotonic() > next_time:
            announcement = announce(announcement)
            next_time = time.monotonic() + ANNOUNCE_EVERY

        # Which kinds of video can this laptop show?
        able = able or decoders.find_working()
        if not able:
            raise SetupProblem("this laptop cannot show H.264 or H.265 video, see Problems in the README")
        if link := door.next_guest(1):
            _show_until_it_ends(laptop, link, bus, able, picture)
        picture.look_after()
    picture.close()


def _show_until_it_ends(laptop, link, bus, able, picture):
    tell(WAITING, FOUND)
    broke = False
    try:
        reason = show(laptop, link, bus, able, picture)
    except OSError as error:
        reason, broke = str(error), not link.goodbye
    except (GLib.Error, RuntimeError) as error:
        # KEEP only the text. The error itself holds on to the old video, about 90 MB of graphics memory.
        reason = str(error)
        link.leave(reason)

    # The main laptop only waits for this one when it will be back in a moment
    if STOP.is_set():
        link.leave()
    link.close()
    log(f"{'a short break' if broke else 'second screen ended'}: {reason} ({link.pictures} pictures)")

    if broke:
        picture.wait()
    else:
        picture.close()
    tell(WAITING, BREAK if broke else "")
