"""The settings. People change them in ~/.config/laptop-second-screen/settings.json."""
import json

from .files import CONFIG, write_private

PATH = f"{CONFIG}/settings.json"

DEFAULTS = {
    # Which laptop this is, "main" or "second". The setup writes this.
    "role": "",
    # Main laptop: where the extra screen appears, "left" or "right"
    "side": "right",
    # Main laptop: the most network speed the picture may use, in Mbit/s
    "max_mbit": 25,
}

# What each setting may be
POSSIBLE = {
    "role": lambda value: value in ("main", "second"),
    "side": lambda value: value in ("left", "right"),
    "max_mbit": lambda value: type(value) is int and 1 <= value <= 1000,
}


class SetupProblem(Exception):
    """Something only the user can fix, like a wrong setting or a missing package."""


def load():
    """The user's settings, with the defaults for everything that is not set."""
    return {**DEFAULTS, **_own()}


def save(**changed):
    """Changes some settings and keeps the others as the user wrote them."""
    write_private(PATH, json.dumps({**_own(), **changed}, indent=2) + "\n")


def _own():
    """Only what is in the file."""
    try:
        with open(PATH, encoding="utf-8") as file:
            mine = json.load(file)
    except FileNotFoundError:
        mine = {}
    except ValueError as error:
        raise SetupProblem(f"{PATH} is not valid: {error}") from None

    # People edit this file by hand, so say exactly what is wrong
    if not isinstance(mine, dict):
        raise SetupProblem(f"{PATH} is not valid: it must start with {{ and end with }}")
    for name, value in mine.items():
        if name not in POSSIBLE or not POSSIBLE[name](value):
            raise SetupProblem(f"{PATH}: {json.dumps({name: value})} is not possible")
    return mine
