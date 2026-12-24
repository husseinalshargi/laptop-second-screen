"""The service on the main laptop, one for each second laptop. It shares a screen whenever that laptop is there."""
import time

from gi.repository import GLib

from .. import STOP, log
from ..dbus import notify, session_bus
from ..network.finder import find
from ..network.link import EARLY
from ..settings import SetupProblem
from ..status import PROBLEM, WAITING, tell
from ..video import pipeline
from .extra_screen import PermissionDenied
from .sharing import ENDED_BY_USER, share

# Seconds between two looks for the second laptop
LOOK_EVERY = 5


def run(laptop):
    """Keeps the second screen working until the service is stopped or the user stops sharing."""
    pipeline.prepare()
    if not pipeline.Gst.ElementFactory.find("pipewiresrc"):
        raise SetupProblem("GStreamer's plugin for PipeWire is missing, run this app with the word install")

    log("looking for the second laptop")
    tell(WAITING)
    bus, looks, failures, broken = session_bus(), 0, 0, set()
    while not STOP.is_set():
        # Try the last address every time, and search the whole network every sixth time.
        # Two laptops that never met have no last address, so search every time.
        link = find(laptop, everywhere=looks % 6 == 0 or not laptop.recall("address"))
        looks += 1
        if not link:
            STOP.wait(LOOK_EVERY)
            continue

        started, failed = time.monotonic(), False
        try:
            reason = share(laptop, link, bus, broken)
        except PermissionDenied:
            reason = ENDED_BY_USER
        except OSError as error:
            # Leaving this early means that the second laptop could not show the picture
            reason, failed = str(error), time.monotonic() - started < EARLY
        except (GLib.Error, RuntimeError) as error:
            # KEEP only the text. The error itself holds on to the old video, about 90 MB of graphics memory.
            reason, failed = str(error), True
        finally:
            link.close()
        log(f"second screen is off: {reason} ({link.pictures} pictures, slowest {link.slowest * 1000:.0f} ms)")

        # Then it stays off until the user turns it on again or signs in again
        if reason == ENDED_BY_USER:
            return

        # One failure can happen, for example after sleep. Tell the user about the second one in a row.
        failures = failures + 1 if failed else 0
        tell(PROBLEM, reason) if failures >= 2 else tell(WAITING)
        if failures == 2:
            notify("The second screen does not work", reason)

        # KEEP the longer and longer pause after a failure, or the screens keep flashing on and off
        STOP.wait(min(5 * 2 ** (failures - 1), 120) if failures else 1)
