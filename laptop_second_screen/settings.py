"""What people can set for each paired laptop, in ~/.config/laptop-second-screen/laptop-1/settings.json and so on."""
import json

from .files import recall, write_private

DEFAULTS = {
    # What this laptop is for the other one. "main" has the desktop, and "second" shows the extra screen.
    "role": "",
    # The name of the other laptop. It is empty until both have met.
    "name": "",
    # Main laptop: where the extra screen appears, "left" or "right"
    "side": "right",
    # Main laptop: the most network speed the picture may use, in Mbit/s
    "max_mbit": 25,
}

# What each setting may be
POSSIBLE = {
    "role": lambda value: value in ("main", "second"),
    "name": lambda value: isinstance(value, str),
    "side": lambda value: value in ("left", "right"),
    "max_mbit": lambda value: type(value) is int and 1 <= value <= 1000,
}


class SetupProblem(Exception):
    """Something only the user can fix, like a wrong setting or a missing package."""


def load(path):
    """The user's settings, with the defaults for everything that is not set."""
    return {**DEFAULTS, **_own(path)}


def save(path, **changed):
    """Changes some settings and keeps the others as the user wrote them."""
    write_private(path, json.dumps({**_own(path), **changed}, indent=2) + "\n")


def others_may_click():
    """The switch in the window's settings. It counts for all second laptops of this one."""
    return recall("control") == "yes"


def _own(path):
    """Only what is in the file."""
    try:
        with open(path, encoding="utf-8") as file:
            mine = json.load(file)
    except FileNotFoundError:
        mine = {}
    except ValueError as error:
        raise SetupProblem(f"The settings have a mistake: {error}. They are in {path}") from None

    # People edit this file by hand, so say exactly what is wrong
    if not isinstance(mine, dict):
        raise SetupProblem(f"The settings must start with {{ and end with }}. They are in {path}")
    for name, value in mine.items():
        if name not in POSSIBLE or not POSSIBLE[name](value):
            raise SetupProblem(f"The setting {json.dumps({name: value})} is not possible. It is in {path}")
    return mine
