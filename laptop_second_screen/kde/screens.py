"""Asks KDE which screens there are, and puts the extra ones beside the others."""
import json
import re
import subprocess
import time

from .. import APP_ID, log
from ..dbus import kde_version
from ..files import recall, remember

# KDE puts the ID of the laptop at the end of the name of its extra screen
EXTRA = re.compile(rf"{re.escape(APP_ID)}\.Laptop\d+$")
NUMBER = re.compile(r"\.Laptop\d+\b")


def own_screen():
    """The name of this laptop's main screen, its size in pixels, and the size that a window has when it fills it."""
    own = _screens()
    if not own:
        return "", [1920, 1080], [1920, 1080]
    name, size, scale = own[0]["name"], own[0]["size"], own[0].get("scale", 1)

    # Video needs even numbers
    pixels = [size["width"] // 2 * 2, size["height"] // 2 * 2]
    return name, pixels, [size["width"] / scale, size["height"] / scale]


def turn_on():
    """Turns the screens of this laptop on, when KDE has turned them off to save power."""
    _kscreen("--dpms", "on")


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


def arrange(sides):
    """Puts the extra screens on their sides. `sides` has "left" or "right" for the ID of each laptop with a screen now.

    KDE remembers the places for every set of screens, also when the user changes them. So call this whenever a screen
    has come, gone or changed its size. It only moves something for a new set, a new side or a new size.
    Returns False when it has to be called again, because KDE is just adding or removing a screen.
    """
    screens = _screens()
    if {found[0] for screen in screens if (found := EXTRA.search(screen["name"]))} != set(sides):
        return False
    left, right = ([screen for laptop in sides for screen in screens
                    if sides[laptop] == side and screen["name"].endswith(laptop)] for side in ("left", "right"))
    own = [screen for screen in screens if screen not in left + right]

    known = json.loads(recall("arranged") or "{}")
    names = _names(screens, known)
    wanted = " | ".join(" ".join(f"{screen['name']} {_size(screen)}" for screen in part)
                        for part in (left, sorted(own, key=lambda screen: screen["name"]), right))
    if known.get(names) == wanted or not own:
        return True

    # From left to right, and the first laptop is always the one next to the own screens. KEEP the extra screens
    # at the height of their neighbour, or the mouse cannot cross over when one screen stands above another.
    first, last = min(own, key=_left_edge), max(own, key=_right_edge)
    places, edge = [], 0
    for screen in reversed(left):
        places.append((screen, edge, first["pos"]["y"]))
        edge += _width(screen)

    # The own screens move together. KDE puts a new monitor behind an extra screen, and that would leave a hole here.
    reach = _left_edge(first)
    shift = edge - reach
    for screen in sorted(own, key=_left_edge):
        shift -= max(0, _left_edge(screen) - reach)
        reach = max(reach, _right_edge(screen))
        places.append((screen, _left_edge(screen) + shift, screen["pos"]["y"]))
    edge = reach + shift
    for screen in right:
        places.append((screen, edge, last["pos"]["y"]))
        edge += _width(screen)

    # KEEP the extra screens last in line. If one becomes the main screen, the panel moves there.
    orders = [f"output.{screen['id']}.position.{x},{y}" for screen, x, y in places]
    orders += [f"output.{screen['id']}.priority.{number}" for number, screen in enumerate([*own, *left, *right], 1)]
    _kscreen(*orders)

    # Look again, to be sure that it worked
    time.sleep(1)
    now = _screens()
    edges = {screen["name"]: _left_edge(screen) for screen in now}
    same = edges.keys() == {screen["name"] for screen in screens}
    if same and all(abs(edges[screen["name"]] - x) < 2 for screen, x, _y in places):
        known[names] = wanted
        log("put the extra screens on their sides")
    else:
        # KEEP forgetting the screens that are there now, too. When one has come or gone in this moment, all of them
        # have other numbers, so the orders have moved the wrong ones, and KDE remembers that.
        for unsure in names, _names(now, known):
            known.pop(unsure, None)
        log("the extra screens could not be moved")
    remember("arranged", json.dumps(known))
    return same


def _names(screens, known):
    """One name for this set of screens. `known` has the names of the other sets."""
    names = " ".join(sorted(screen["name"] for screen in screens))

    # KEEP this. As long as no two extra screens were there together, KDE takes all of them for the same one, and each
    # one comes up where the last one was.
    if all(len(NUMBER.findall(key)) < 2 for key in (names, *known)):
        names = NUMBER.sub("", names)
    return names


def _screens():
    """All screens that are on, the main one first."""
    try:
        screens = json.loads(_kscreen("-j"))["outputs"]
    except (ValueError, KeyError):
        return []

    # KDE does not say "enabled" for extra screens, so only skip the ones that are really off
    screens = [screen for screen in screens if screen.get("enabled") is not False and screen.get("size")]
    return sorted(screens, key=lambda screen: screen.get("priority", 99))


def _size(screen):
    return f"{screen['size']['width']}x{screen['size']['height']}/{screen.get('scale', 1)}"


def _left_edge(screen):
    return screen["pos"]["x"]


def _right_edge(screen):
    return screen["pos"]["x"] + _width(screen)


def _width(screen):
    return round(screen["size"]["width"] / screen.get("scale", 1))


def _kscreen(*orders):
    command = ["kscreen-doctor", *orders]
    try:
        return subprocess.run(command, capture_output=True, text=True, check=False, timeout=10).stdout
    except subprocess.TimeoutExpired:
        # KDE hangs, for example because it starts again at the moment
        return ""
