"""Pairs two complete KDE desktops with each other, like two real laptops: over the network, with a code and a picture.

    python3 tests/real/pair_check.py

It takes about a minute. Both desktops are invisible, and the app that you use does not notice them.
"""
import os
import random
import subprocess
import sys
import tempfile
import time
import traceback

from invisible_desktop import FOLDER, passed, run_inside

# Both desktops leave notes for each other in this folder. In real life, the user goes from one laptop to the other.
NOTES = os.environ.get("CHECK_NOTES", "")
IS_SECOND = "CHECK_SECOND" in os.environ
FAILED = []


def check(name, good, detail=""):
    where = "second laptop" if IS_SECOND else "main laptop"
    print(f"{'ok  ' if good else 'FAIL'}  {where}: {name} {detail}", flush=True)
    if not good:
        FAILED.append(name)


def on_the_main_laptop(app):
    app.run("install")
    wait_until(app.desk)
    app.ask("Add")
    app.allow_screen(1)
    write("code", app.desk()["code"])
    check("the other laptop has come", wait_until(lambda: app.laptop(1)["doing"] == "on", 80), app.laptop(1))
    check("KDE has a screen for it", wait_until(lambda: extra_screen(1) is not None))

    # Turning it off and on again must be enough to get the picture back
    read("it is on")
    app.ask("Turn", "1", "off")
    read("it is waiting")
    app.ask("Turn", "1", "on")
    read("it is on again")

    # The user takes the second laptop out of the pair, but not this one
    check("it waits when the other laptop does not want anymore",
          wait_until(lambda: app.laptop(1)["doing"] == "waiting"), app.laptop(1))
    check("the app can be removed", app.run("remove").returncode == 0)


def on_the_second_laptop(app):
    app.run("install")
    wait_until(app.desk)

    # Many people first click the same button on both laptops
    app.ask("Add")
    code = read("code")
    check("a code that is too short is explained", "12 letters" in app.ask("Join", code[:9])[0])
    app.ask("Join", code[:-1] + ("A" if code[-1] != "A" else "B"))
    check("a mistyped code is noticed",
          wait_until(lambda: "different code" in app.laptop(1)["text"], 40), app.laptop(1))

    app.ask("Join", code)
    check("its own code is gone", app.desk()["code"] == "" and len(app.desk()["laptops"]) == 1, app.desk())
    said = set()
    check("with the right code the picture comes",
          wait_until(lambda: said.add(app.laptop(1)["text"]) or app.laptop(1)["doing"] == "on", 60), app.laptop(1))
    check("and nobody says that the code is wrong", not any("different" in text for text in said), said)
    write("it is on")
    check("it waits when the main laptop turns it off", wait_until(lambda: app.laptop(1)["doing"] == "waiting", 20))
    write("it is waiting")
    check("the picture comes back", wait_until(lambda: app.laptop(1)["doing"] == "on", 40))
    app.ask("Remove", "1")
    check("it can leave the pair", app.desk()["laptops"] == [])
    write("it is on again")
    check("the app can be removed", app.run("remove").returncode == 0)


def write(name, text=""):
    with open(f"{NOTES}/new", "w", encoding="utf-8") as note:
        note.write(text)
    os.rename(f"{NOTES}/new", f"{NOTES}/{name}")


def read(name):
    """Waits for a note from the other desktop and returns what is in it."""
    if not wait_until(lambda: os.path.exists(f"{NOTES}/{name}"), 100):
        raise TimeoutError(f"the other desktop never said: {name}")
    with open(f"{NOTES}/{name}", encoding="utf-8") as note:
        return note.read()


def run_both():
    with tempfile.TemporaryDirectory(prefix="laptop-second-screen-notes-") as notes:
        os.environ |= {"CHECK_NOTES": notes, "CHECK_PORT": str(random.randint(17200, 17900))}
        second = subprocess.Popen([sys.executable, "-B", os.path.abspath(__file__)],
                                  env={**os.environ, "CHECK_SECOND": "yes"})

        # Two desktops that start in the same moment would only be slow
        time.sleep(1)
        good = run_inside(__file__)
        return second.wait() == 0 and good


if __name__ == "__main__":
    if not FOLDER:
        good = run_inside(__file__) if IS_SECOND else run_both()
        sys.exit(None if good else "NOT PASSED")
    import whole_desktop
    from whole_desktop import extra_screen, wait_until
    try:
        (on_the_second_laptop if IS_SECOND else on_the_main_laptop)(whole_desktop.start())
        if not FAILED:
            passed()
    except Exception:
        traceback.print_exc(file=sys.stdout)
    finally:
        whole_desktop.stop()
