"""Asks KDE which screens there are, and puts the extra screen beside the others."""
import json
import subprocess
import time

from .. import APP_ID, log
from ..dbus import kde_version
from ..files import recall, remember


def own_size():
    """The size of this laptop's main screen in pixels."""
    _extra, own = _screens()
    if not own:
        return [1920, 1080]

    # Video needs even numbers
    return [own[0]["size"]["width"] // 2 * 2, own[0]["size"]["height"] // 2 * 2]


def possible_size(wanted):
    """The size that an extra screen can have.

    Before version 6.8, KDE always makes it 1920x1080. The second laptop then scales the picture.
    """
    # KEEP this check. The other laptop sends the size, and it becomes a part of the text for the video steps.
    # With other words in it, that laptop could read and write files on this one.
    if not isinstance(wanted, list) or [type(number) for number in wanted] != [int, int]:
        raise RuntimeError("The other laptop sent a screen size that is not a size.")
    if not all(16 <= number <= 16384 for number in wanted):
        raise RuntimeError("The other laptop sent a screen size that is not possible.")
    return wanted if kde_version() >= (6, 8) else [1920, 1080]


def place_beside(side, size):
    """Moves the extra screen to this side. After that, KDE remembers where the user puts it."""
    # Do this again when the size changes, or a gap between the screens stops the mouse
    place = f"{side} {size[0]}x{size[1]}"
    if recall("placed") == place:
        return
    extra, own = _wait_for_screens()
    if not extra:
        log("the extra screen did not appear in the display settings")
        return

    # Left: the extra screen starts at 0 and the others move right. Right: it starts where the others end.
    first = min(own, key=lambda screen: screen["pos"]["x"])
    last = max(own, key=_right_edge)
    shift = (_width(extra) if side == "left" else 0) - first["pos"]["x"]
    places = [(screen, screen["pos"]["x"] + shift, screen["pos"]["y"]) for screen in own]

    # KEEP it at the height of its neighbour, or the mouse cannot cross over when one screen stands above another
    if side == "left":
        places.append((extra, 0, first["pos"]["y"]))
    else:
        places.append((extra, _right_edge(last) + shift, last["pos"]["y"]))

    # KEEP the extra screen last in line. If it becomes the main screen, the panel moves there.
    orders = [f"output.{screen['id']}.position.{x},{y}" for screen, x, y in places]
    orders += [f"output.{screen['id']}.priority.{number}" for number, screen in enumerate([*own, extra], 1)]
    _kscreen(*orders)

    # Look again, to be sure that it worked
    time.sleep(1)
    extra, own = _screens()
    if extra and own and (extra["pos"]["x"] < own[0]["pos"]["x"]) == (side == "left"):
        remember("placed", place)
        log(f"placed the extra screen on the {side}")
    else:
        log("the extra screen could not be moved")


def _wait_for_screens():
    """The extra screen needs a moment to appear, so this looks for up to five seconds."""
    for _ in range(20):
        time.sleep(0.25)
        extra, own = _screens()
        if extra and own:
            return extra, own
    return None, []


def _screens():
    """The extra screen, and the laptop's own screens with the main one first."""
    try:
        screens = json.loads(_kscreen("-j"))["outputs"]
    except (ValueError, KeyError):
        return None, []

    # KDE does not say "enabled" for extra screens, so only skip the ones that are really off
    screens = [screen for screen in screens if screen.get("enabled") is not False and screen.get("size")]
    own = [screen for screen in screens if APP_ID not in screen["name"]]
    extra = next((screen for screen in screens if APP_ID in screen["name"]), None)
    return extra, sorted(own, key=lambda screen: screen.get("priority", 99))


def _right_edge(screen):
    return screen["pos"]["x"] + _width(screen)


def _width(screen):
    return round(screen["size"]["width"] / screen.get("scale", 1))


def _kscreen(*orders):
    return subprocess.run(["kscreen-doctor", *orders], capture_output=True, text=True, check=False).stdout
