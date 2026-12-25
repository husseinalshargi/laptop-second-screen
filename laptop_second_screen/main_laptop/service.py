"""The service on the main laptop, one for each second laptop. It shares a screen whenever that laptop is there."""
import time

from gi.repository import GLib

from .. import STOP, log
from ..dbus import notify, session_bus
from ..files import forget
from ..network.finder import find
from ..network.link import PATIENCE
from ..settings import SetupProblem
from ..status import BREAK, PROBLEM, STARTING, WAITING, tell
from ..video import pipeline
from .extra_screen import ExtraScreen
from .portal import PermissionDenied
from .sharing import CHANGED, ENDED_BY_USER, share

# Seconds between two looks for the second laptop
LOOK_EVERY = 5


def run(laptop):
    """Keeps the second screen working until the service is stopped or the user stops sharing."""
    pipeline.prepare()
    if not pipeline.Gst.ElementFactory.find("pipewiresrc"):
        # The next time somebody opens the app, it installs everything again
        forget("installed")
        raise SetupProblem("GStreamer's plugin for PipeWire is missing. Open the app again, then it brings the plugin.")

    log("looking for the second laptop")
    tell(WAITING, STARTING)
    screen = ExtraScreen(laptop, session_bus())
    try:
        _keep_sharing(laptop, screen)
    finally:
        screen.close()

    # The user has stopped it in KDE. That is the same as the switch in the window, so it also stays off.
    if not STOP.is_set():
        from ..setup import services
        services.turn(laptop, False)


def _keep_sharing(laptop, screen):
    """Returns when the service is stopped, or when the user has stopped sharing in KDE."""
    looks, failures, broken, too_late = 0, 0, set(), 0
    while not STOP.is_set():
        # After a break in the connection, the screen is still open for a while
        if screen.has_ended():
            log(ENDED_BY_USER)
            return
        if screen.is_open() and (screen.has_crashed() or time.monotonic() > too_late):
            log("the second laptop did not come back in time")
            screen.close()
            tell(WAITING)

        # Try the last address every time, and search the whole network every sixth time. Two laptops that never met
        # have no last address. And after a break the other one is often back in a moment, but with a new address.
        hurry = screen.is_open()
        link = find(laptop, everywhere=hurry or looks % 6 == 0 or not laptop.recall("address"))
        looks += 1
        if not link:
            # It is not there, or not anymore after a problem. After a break, the window knows it already.
            if (looks == 1 or failures) and not hurry:
                tell(WAITING)
            failures = 0
            STOP.wait(1 if hurry else LOOK_EVERY)
            continue

        reason, failed, broke = _share_once(laptop, link, screen, broken)
        numbers = f"({link.pictures} pictures, slowest {link.slowest * 1000:.0f} ms)"
        log(f"{'a short break' if broke else 'second screen is off'}: {reason} {numbers}")

        if reason == ENDED_BY_USER:
            return

        # One failure can happen, for example after sleep. Tell the user about the second one in a row.
        failures = failures + 1 if failed else 0
        if broke and failures < 2 and screen.is_open():
            # The screen stays for a while after the last picture, and all windows stay on it
            if link.pictures:
                too_late = time.monotonic() + PATIENCE
            tell(WAITING, BREAK)
        else:
            screen.close()
            tell(PROBLEM, reason) if failures >= 2 else tell(WAITING)
        if failures == 2:
            notify("The second screen does not work", reason)

        # KEEP the longer and longer pause after a failure, or the screens keep flashing on and off
        STOP.wait(min(5 * 2 ** (failures - 1), 120) if failures else 1)


def _share_once(laptop, link, screen, broken):
    """Returns why it ended, if this was a failure, and if it is only a break and both will be back in a moment."""
    broke = failed = False
    try:
        reason = share(laptop, link, screen, broken)
        broke = reason == CHANGED
    except PermissionDenied:
        reason = ENDED_BY_USER
    except OSError as error:
        # Without any picture, it is more than a break. Maybe the second laptop never answers.
        reason, broke = str(error), not link.goodbye
        failed = bool(link.problem) or (broke and not link.pictures)
    except (GLib.Error, RuntimeError) as error:
        # KEEP only the text. The error itself holds on to the old video, about 90 MB of graphics memory.
        reason, failed = getattr(error, "message", str(error)), True

    # The second laptop only waits for this one when it will be back in a moment
    if STOP.is_set() or reason == ENDED_BY_USER:
        link.leave()
    link.close()
    return reason, failed, broke
