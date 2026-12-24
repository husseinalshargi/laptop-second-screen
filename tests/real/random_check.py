"""Plays a random game with two complete KDE desktops. Both laptops are turned on and off, fall asleep and crash.

    python3 tests/real/random_check.py
    GAME=4711 python3 tests/real/random_check.py     plays the same game once more

It takes about three minutes. After every round, both laptops have to do again what their users want.
"""
import itertools
import os
import random
import sys
import traceback
from contextlib import suppress

import whole_desktop
from gi.repository import GLib
from invisible_desktop import FOLDER, look, passed, tell_kwin
from two_desktops import IS_SECOND, read, run_both, write
from whole_desktop import ID, crash, real_systemctl, screens, sign_in_again, wait_until

ROUNDS = 6
GAME = os.environ.setdefault("GAME", str(random.randrange(10000)))
LAPTOP, APP = f"app-{ID}.Laptop1.service", f"app-{ID}.service"
ORDERS = itertools.count(1)


def rest(seconds):
    wait_until(lambda: False, seconds)


def kill(service, signal="KILL"):
    real_systemctl("kill", f"--signal={signal}", "--kill-whom=main", service)


def sleep(seconds):
    """The laptop falls asleep. Nothing goes on there, and the other one hears nothing from it."""
    kill(LAPTOP, "STOP")
    rest(seconds)
    kill(LAPTOP, "CONT")


# What can happen to both laptops, and what only happens to one of them
BOTH = {
    "the user turns it on": lambda app: app.ask("Turn", "1", "on"),
    "the user turns it off": lambda app: app.ask("Turn", "1", "off"),
    "the user presses the keys": lambda app: app.run("toggle"),
    "it sleeps for 3 seconds": lambda app: sleep(3),
    "it sleeps for 8 seconds": lambda app: sleep(8),
    "it sleeps for 30 seconds": lambda app: sleep(30),
    "the service of the other laptop crashes": lambda app: kill(LAPTOP),
    "the service of the app crashes": lambda app: kill(APP),
    "the user signs out and in again": lambda app: sign_in_again(),
}
MAIN = BOTH | {
    "a part of KDE crashes": lambda app: crash("xdg-desktop-portal-kde"),
    "PipeWire crashes": lambda app: crash("pipewire", "wireplumber"),
    "the user wants another quality": lambda app: app.ask("Quality", random.choice(("10", "25", "50"))),
}
SECOND = BOTH | {
    "the user closes the picture": lambda app: tell_kwin(
        f"workspace.windowList().filter(window => window.resourceClass === '{ID}').forEach(it => it.closeWindow());"),
    "the user deletes the desktop of the picture": lambda app: tell_kwin(
        "workspace.desktops.filter(desktop => desktop.name === 'Second screen').forEach(it => "
        "workspace.removeDesktop(it));"),
}


def happen(app, what):
    # The user can also click in the moment when the service crashes. Then nothing happens.
    with suppress(GLib.Error):
        (SECOND if IS_SECOND else MAIN)[what](app)


def state(app):
    """What the user of this laptop wants, what the window says, and how many extra screens or pictures there are."""
    try:
        doing = app.laptop(1)["doing"]
    except (GLib.Error, TypeError):
        doing = "nobody answers"
    pictures = sum(window["name"] == ID for window in look(ID)[0]["windows"]) if IS_SECOND else sum(
        name.endswith(f"{ID}.Laptop1") for name in screens())
    return {"wanted": app.recall(1, "switch") != "off", "doing": doing, "pictures": pictures}


def order(what):
    """Lets something happen on the second laptop, and returns its state."""
    number = next(ORDERS)
    write(f"order-{number}", what)
    return read(f"answer-{number}")


def agree(app):
    """True when both laptops do what their users want. There is only a picture when both are on."""
    states = [state(app), order("look")]
    if states[0]["doing"] == "asking":
        # A crash in exactly the wrong moment has cost the permission. Nobody here could click in KDE's window.
        app.allow_screen(1)
        kill(LAPTOP)
    both = all(it["wanted"] for it in states)
    return all((it["doing"], it["pictures"]) == (("on", 1) if both else ("waiting" if it["wanted"] else "off", 0))
               for it in states)


def play(app):
    """The main laptop rolls the dice for both."""
    dice, good = random.Random(GAME), True
    print(f"game {GAME}")
    for number in range(1, ROUNDS + 1):
        # A game is only interesting while the screen is on
        MAIN["the user turns it on"](app)
        order("the user turns it on")
        for _ in range(dice.randint(1, 4)):
            second = dice.random() < 0.5
            what = dice.choice(list(SECOND if second else MAIN))
            print(f"      {'second' if second else 'main'} laptop: {what}", flush=True)
            order(what) if second else happen(app, what)
            rest(dice.choice((0, 0.5, 2)))
        fits = wait_until(lambda: agree(app), 60)
        print(f"{'ok  ' if fits else 'FAIL'}  round {number}", "" if fits else (state(app), order("look")), flush=True)
        good = good and fits
    order("the end")
    return good


def obey(app):
    """The second laptop does what the main one has rolled."""
    app.ask("Join", read("code"))
    for number in itertools.count(1):
        what = read(f"order-{number}", 200)
        if what in SECOND:
            happen(app, what)
        write(f"answer-{number}", state(app))
        if what == "the end":
            break
    return True


def pair(app):
    app.ask("Add")
    app.allow_screen(1)
    write("code", app.desk()["code"])
    if not wait_until(lambda: app.laptop(1)["doing"] == "on", 80):
        raise RuntimeError(f"the laptops do not find each other: {app.laptop(1)}")


def run_check(app):
    app.run("install")
    wait_until(app.desk)
    if not IS_SECOND:
        pair(app)
    good, errors = (obey if IS_SECOND else play)(app), app.errors()
    print(*(f"FAIL  {'second' if IS_SECOND else 'main'} laptop: {error}" for error in errors), sep="\n", end="")
    if good and not errors:
        passed()


if __name__ == "__main__":
    if not FOLDER:
        sys.exit(None if run_both(__file__) else f"NOT PASSED: game {GAME}")
    try:
        run_check(whole_desktop.start())
    except Exception:
        traceback.print_exc(file=sys.stdout)
    finally:
        whole_desktop.stop()
