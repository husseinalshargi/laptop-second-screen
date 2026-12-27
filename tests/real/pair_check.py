"""Pairs two complete KDE desktops with each other, like two real laptops: over the network, with a code and a picture.

    python3 tests/real/pair_check.py

It takes about a minute. Both desktops are invisible, and the app that you use does not notice them.
"""
import subprocess
import sys
import traceback

import whole_desktop
from invisible_desktop import FOLDER, look, passed
from two_desktops import IS_SECOND, read, run_both, write
from user import User
from whole_desktop import ID, Question, extra_screen, mouse, pointer_is_visible, real_systemctl, wait_until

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
    let_it_click(app)

    # The user takes the second laptop out of the pair, but not this one
    check("it waits when the other laptop does not want anymore",
          wait_until(lambda: app.laptop(1)["doing"] == "waiting"), app.laptop(1))
    check("the app can be removed", app.run("remove").returncode == 0)


def let_it_click(app):
    """The user turns the switch in the settings on, and there is a window with a text field on the extra screen."""
    app.allow_control(f"{ID}.Laptop1")
    app.ask("Control", "on")
    question = Question()
    write("click here", question.way)
    check("a click and some keys come from the second laptop", question.answer(40) == "hi")
    question.close()
    write("come here")
    check("its mouse goes on to the main laptop's own screen", wait_until(lambda: mouse()[0] < 1920), mouse())

    # The main laptop hangs, so it says no goodbye
    real_systemctl("kill", "--signal=STOP", f"app-{ID}.Laptop1.service")
    write("it hangs")
    read("the mouse is back")
    real_systemctl("kill", "--signal=CONT", f"app-{ID}.Laptop1.service")
    read("the picture is back")


def click(app):
    """This user moves the mouse over the picture, clicks into the text field and types."""
    way = read("click here")
    check("this laptop may click and type", wait_until(lambda: app.fact("may-type") == "yes", 20))
    user = User(app)
    for part in way:
        user.move(*part)
    user.click()
    user.type("hi\n")
    read("come here")
    check("nobody sees its own mouse over the picture", is_hidden(user))
    user.move(-1920, 0)
    read("it hangs")

    # KDE hides a mouse that rests for 5 seconds, so this user moves it all the time
    check("over an old picture, the user has the mouse back",
          wait_until(lambda: user.move(5, 5) or pointer_is_visible(), 15))
    check("the window hears about the break", wait_until(lambda: app.laptop(1)["doing"] == "waiting", 10))
    write("the mouse is back")
    check("the picture comes back after a break", wait_until(lambda: app.laptop(1)["doing"] == "on", 40))
    check("then its own mouse is hidden again", is_hidden(user))
    write("the picture is back")


def is_hidden(user):
    """Moves the mouse once and looks for it. The picture below may still change for a moment."""
    user.move(5, 5)
    return wait_until(lambda: not pointer_is_visible(), 3)


def open_a_program():
    """This user opens a program while the picture covers the screen."""
    program = subprocess.Popen(["kdialog", "--msgbox", "hello"], stderr=subprocess.DEVNULL)

    def is_visible():
        desktop, picture = look(ID)
        window = next((it for it in desktop["windows"] if it["name"].endswith("kdialog")), {})
        on_its_own = window.get("desktops") == [desktop["current"]] != picture.get("desktops")
        return on_its_own and desktop["active"] == window["name"]

    check("a new window does not hide behind the picture", wait_until(is_visible, 10), look(ID)[0])
    program.kill()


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
    write("it is on again")
    click(app)
    open_a_program()
    app.ask("Remove", "1")
    check("it can leave the pair", app.desk()["laptops"] == [])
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
