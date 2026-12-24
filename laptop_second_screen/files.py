"""The app's private files, and small facts to remember."""
import os
from contextlib import suppress

from . import log


def _folder(variable, default):
    base = os.environ.get(variable) or os.path.expanduser(default)
    return os.path.join(base, "laptop-second-screen")


CONFIG = _folder("XDG_CONFIG_HOME", "~/.config")
STATE = _folder("XDG_STATE_HOME", "~/.local/state")


def recall(name):
    """A fact saved with remember(), or an empty text."""
    try:
        with open(f"{STATE}/{name}", encoding="utf-8") as file:
            return file.read().strip()
    except OSError:
        return ""


def remember(name, text):
    """Saves a small fact for the next time. The app also works without it, for example with a full disk."""
    try:
        write_private(f"{STATE}/{name}", text)
    except OSError as error:
        log(f"could not remember the {name}:", error)


def forget(name):
    with suppress(FileNotFoundError):
        os.remove(f"{STATE}/{name}")


def write_private(path, text):
    """Writes a file that only this user can read."""
    os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)

    # Write a new file first and then swap them, so a crash never leaves half a file
    new = os.open(f"{path}.new", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with open(new, "w", encoding="utf-8") as file:
        file.write(text)
    os.replace(f"{path}.new", path)
