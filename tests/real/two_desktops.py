"""Runs a check in two invisible desktops at once, one for each laptop, and lets both talk to each other."""
import json
import os
import random
import subprocess
import sys
import tempfile
import time

from invisible_desktop import run_inside
from whole_desktop import wait_until

# Both desktops leave notes for each other in this folder. In real life, the user goes from one laptop to the other.
NOTES = os.environ.get("CHECK_NOTES", "")
IS_SECOND = "CHECK_SECOND" in os.environ


def run_both(script):
    """Returns true when the script says in both desktops that it passed."""
    if IS_SECOND:
        return run_inside(script)
    with tempfile.TemporaryDirectory(prefix="laptop-second-screen-notes-") as notes:
        os.environ |= {"CHECK_NOTES": notes, "CHECK_PORT": str(random.randint(17200, 17900))}
        second = subprocess.Popen([sys.executable, "-B", os.path.abspath(script), *sys.argv[1:]],
                                  env={**os.environ, "CHECK_SECOND": "yes"})

        # Two desktops that start in the same moment would only be slow
        time.sleep(1)
        good = run_inside(script)
        return second.wait() == 0 and good


def write(name, what=None):
    with open(f"{NOTES}/new-{IS_SECOND}", "w", encoding="utf-8") as note:
        json.dump(what, note)
    os.rename(f"{NOTES}/new-{IS_SECOND}", f"{NOTES}/{name}")


def read(name, seconds=100):
    """Waits for a note from the other desktop and returns what is in it."""
    if not wait_until(lambda: os.path.exists(f"{NOTES}/{name}"), seconds):
        raise TimeoutError(f"the other desktop never said: {name}")
    with open(f"{NOTES}/{name}", encoding="utf-8") as note:
        return json.load(note)
