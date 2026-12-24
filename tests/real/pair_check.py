"""Pairs two complete KDE desktops with each other, like two real laptops: over the network, with a code and a picture.

    python3 tests/real/pair_check.py

It takes about a minute. Both desktops are invisible, and the app that you use does not notice them.
"""
import sys
import traceback

import whole_desktop
from invisible_desktop import FOLDER, passed
from two_desktops import IS_SECOND, read, run_both, write
from whole_desktop import extra_screen, wait_until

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


if __name__ == "__main__":
    if not FOLDER:
        sys.exit(None if run_both(__file__) else "NOT PASSED")
    try:
        app = whole_desktop.start()
        (on_the_second_laptop if IS_SECOND else on_the_main_laptop)(app)
        print(*app.log(), sep="\n") if FAILED else passed()
    except Exception:
        traceback.print_exc(file=sys.stdout)
    finally:
        whole_desktop.stop()
