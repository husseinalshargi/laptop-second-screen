"""The service on the main laptop. It looks for the second laptop and shares a screen whenever it is there."""
import fcntl
import time
from contextlib import suppress

from gi.repository import GLib

from .. import STOP, log
from ..dbus import notify, session_bus
from ..files import STATE
from ..network.finder import find
from ..network.link import EARLY
from ..settings import SetupProblem
from ..video import pipeline
from .extra_screen import PermissionDenied
from .sharing import ENDED_BY_USER, share

# Seconds between two looks for the second laptop
LOOK_EVERY = 5


def run(key, settings):
    """Keeps the second screen working until the service is stopped."""
    pipeline.prepare()
    if not pipeline.Gst.ElementFactory.find("pipewiresrc"):
        raise SetupProblem("the PipeWire package for GStreamer is missing, see the README for the packages")

    # Two copies would create two extra screens. The system frees this lock when the app ends.
    with open(f"{STATE}/lock", "w", encoding="ascii") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            log("already running")
            return
        log("looking for the second laptop")
        _look_and_share(session_bus(), key, settings)


def _look_and_share(bus, key, settings):
    looks = failures = 0
    ended_by_user = False
    broken = set()

    while not STOP.is_set():
        # Try the last address every time, and search the whole network every sixth time
        link = find(key, everywhere=looks % 6 == 0)
        looks += 1

        # The user stopped sharing in KDE, so stay off until the second laptop has been away once
        if link and ended_by_user:
            _wait_until_gone(link)
        ended_by_user = False
        if not link or not link.is_open():
            STOP.wait(LOOK_EVERY)
            continue

        started, failed = time.monotonic(), False
        try:
            reason = share(link, bus, settings, broken)
            ended_by_user = reason == ENDED_BY_USER
        except PermissionDenied:
            log("the user said no to sharing, so the second screen stays off until the next sign-in")
            return
        except OSError as error:
            # Leaving this early means that the second laptop could not show the picture
            reason, failed = str(error), time.monotonic() - started < EARLY
        except (GLib.Error, RuntimeError) as error:
            # KEEP only the text. The error itself holds on to the old video, about 90 MB of graphics memory.
            reason, failed = str(error), True
        finally:
            link.close()
        log(f"second screen is off: {reason} ({link.pictures} pictures, slowest {link.slowest * 1000:.0f} ms)")

        # One failure can happen, for example after sleep. Tell the user about the second one in a row.
        failures = failures + 1 if failed else 0
        if failures == 2:
            notify("The second screen does not work", reason)

        # KEEP the longer and longer pause after a failure, or the screens keep flashing on and off
        STOP.wait(min(5 * 2 ** (failures - 1), 120) if failures else 1)


def _wait_until_gone(link):
    """Stays connected without sharing anything. This ends when the second laptop leaves."""
    with suppress(OSError):
        while not STOP.is_set():
            link.beat()
            STOP.wait(0.5)
    link.close()
