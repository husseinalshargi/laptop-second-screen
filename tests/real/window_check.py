"""Runs the whole app in an invisible KDE desktop and does what a user does in the window.

    python3 tests/real/window_check.py

It takes about a minute. Two pretend laptops connect like real ones, and KDE makes a real extra screen for each.
You see nothing of it, and it does not touch your settings or a running second screen.
"""
import json
import os
import re
import socket
import subprocess
import sys
import threading
import time
import traceback
from functools import partial

from invisible_desktop import FOLDER, passed, run_inside, tell_kwin

HERE = os.path.dirname(os.path.abspath(__file__))
KDE = "org.freedesktop.impl.portal.desktop.kde"
sys.path.insert(0, f"{HERE}/../..")

FAILED = []


def check(name, good, detail=""):
    print(f"{'ok  ' if good else 'FAIL'}  {name} {detail}", flush=True)
    if not good:
        FAILED.append(name)


class SecondLaptop:
    """Lets the main laptop in and counts the pictures that arrive. It has its own address on this computer."""

    def __init__(self, name, number, code):
        self.name, self.address, self.visits, self.pictures = name, f"127.0.0.{number}", 0, 0
        self.may_click = False
        self._key, self._link = pairing.key_from(code), None
        self.come_back()

    def _run(self):
        while True:
            try:
                sock, _ = self._socket.accept()
            except OSError:
                return
            try:
                link = self._link = Link(sock, self._key, main=False)
                link.send({"protocol": 1, "name": self.name, "screen": [1920, 1080],
                           "kinds": ["h265-444", "h265", "h264"]})
                self.may_click = link.next_message(30)["control"]
                self.visits += 1
                link.on_picture = self._count
                link.send({"ready": True})
                while True:
                    link.beat()
                    time.sleep(0.1)
            except OSError:
                sock.close()

    def _count(self, _picture):
        self.pictures += 1

    def use_the_hand(self, events):
        for event in events:
            self._link.send(event, HAND)
            time.sleep(0.03)

    def come_back(self):
        self._socket = socket.create_server((self.address, whole_desktop.PORT))
        threading.Thread(target=self._run, daemon=True).start()

    def vanish(self):
        """Goes away without a word, like a laptop that loses its Wi-Fi."""
        self._socket.shutdown(socket.SHUT_RDWR)
        self._socket.close()
        if self._link:
            self._link.close()

    def leave(self):
        """Goes away like a laptop where the user turns the app off."""
        self._link.leave()
        self.vanish()


def run_checks(app):
    check_the_first_start(app)
    kitchen = add_laptop(app, "kitchen", 1)
    check_the_own_screen(app, kitchen)
    check_the_question(app, kitchen)
    attic = add_laptop(app, "attic", 2)
    check_pictures(kitchen, attic)
    check_quality(app, kitchen)
    check_control(app, kitchen)
    check_a_break(app, kitchen)
    check_a_monitor(app)
    check_sides(app)
    check_switches(app)
    check_a_crash_of_kde(app, kitchen)
    check_the_camera()
    check_stopping_in_kde(app)
    check_modes(app)
    check_a_problem(app)
    check_signing_in(app)
    check_a_broken_window(app)
    check_removing(app)
    print(*app.log(), sep="\n") if FAILED else passed()


def check_the_first_start(app):
    """Nothing is there yet. Opening the app has to be enough."""
    result = app.run()
    check("the app installs itself when it is opened", result.returncode == 0, result.stdout + result.stderr)
    check("and shows its window", wait_until(lambda: "Laptop Second Screen" in windows()), windows())
    check("the window finds its service", wait_until(app.desk) == {
        "page": "share", "code": "", "laptops": [], "keys": "Meta+Shift+P", "autostart": True, "quality": 25,
        "control": False, "version": __version__}, app.desk())
    applet = f"{os.environ['XDG_DATA_HOME']}/plasma/plasmoids/{whole_desktop.ID}/contents/ui/main.qml"
    check("the window is a part of Plasma now", os.path.exists(applet))


def add_laptop(app, name, number):
    """Adds a laptop like a user does: a click here, the code there, and a yes in KDE's window."""
    app.ask("Add")
    code = app.desk()["code"]
    check(f"{name}: there is a code", len(code) == 14)
    app.allow_screen(number)
    app.remember(number, "address", f"127.0.0.{number}")

    # With another code the main laptop must not come in
    if number == 1:
        stranger = SecondLaptop("stranger", 1, "AAAA-AAAA-AAAA")
        time.sleep(6)
        check("a laptop with another code gets nothing", not stranger.pictures and app.desk()["code"] == code)
        stranger.vanish()
        time.sleep(0.5)
    laptop = SecondLaptop(name, number, code)
    check(f"{name}: is on", wait_until(lambda: app.laptop(number)["doing"] == "on", 25), app.laptop(number))
    check(f"{name}: the code is gone and the name is there",
          app.desk()["code"] == "" and app.laptop(number)["name"] == name)
    check(f"{name}: KDE has a screen for it", wait_until(lambda: extra_screen(number) is not None), screens())
    return laptop


def check_the_own_screen(app, laptop):
    """KDE sometimes thinks that the lid is closed. Then it turns the own screen off as soon as another one comes."""
    window = subprocess.Popen(["kdialog", "--msgbox", "my work"], stderr=subprocess.DEVNULL)
    time.sleep(1.5)
    outputs = json.loads(subprocess.run(["kscreen-doctor", "-j"], capture_output=True, check=True).stdout)["outputs"]
    own = next(screen for screen in outputs if whole_desktop.ID not in screen["name"])

    # KDE remembers this for the two screens, as if it had had the idea itself
    subprocess.run(["kscreen-doctor", f"output.{own['id']}.disable"], capture_output=True, check=True)
    time.sleep(1)
    laptop.leave()
    wait_until(lambda: doing(app)[0] == "waiting" and extra_screen(1) is None)
    laptop.come_back()
    wait_until(lambda: doing(app)[0] == "on", 25)
    place = 'print(workspace.windowList().find(w => w.resourceClass.includes("kdialog")).output.name);'
    check("the own screen stays on, and the windows stay there",
          wait_until(lambda: tell_kwin(place) == own["name"], 10), tell_kwin(place))
    check("the second screen is beside it", wait_until(lambda: sorted(screens().values()) == [0, 1920], 10), screens())
    check("and KDE still calls it by its name", extra_screen(1) is not None, screens())
    window.kill()


def check_pictures(*laptops):
    """A window goes to each extra screen. That makes new pictures there, and only there."""
    window = subprocess.Popen(["kdialog", "--msgbox", "hello"], stderr=subprocess.DEVNULL)
    time.sleep(2)
    for number, laptop in enumerate(laptops, 1):
        before = laptop.pictures
        more = partial(lambda laptop, before: laptop.pictures > before, laptop, before)
        tell_kwin(f"""const window = workspace.windowList().find(w => w.resourceClass.includes("kdialog"));
            workspace.sendClientToScreen(window, workspace.screens.find(s => s.name.endsWith("Laptop{number}")));""")
        check(f"{laptop.name}: pictures arrive", wait_until(more), f"({laptop.pictures})")
    window.kill()


def check_quality(app, laptop):
    """Another quality needs a new encoder, but the screen stays."""
    before = laptop.visits
    app.ask("Quality", "10")
    check("a new quality does not take the screen away", stays_for(4), screens())
    check("the new quality is in use", laptop.visits == before + 1 and app.desk()["quality"] == 10, laptop.visits)


def check_the_question(app, laptop):
    """KDE asks the user if the second laptop may click and type. The app has to live with every answer."""
    user = User(app)
    app.ask("Control", "on")
    check("KDE asks the user", wait_until(kde_asks, 10))
    user.type(ESCAPE)
    check("a no takes the switch back", wait_until(lambda: not app.desk()["control"], 10))
    check("but the screen stays", stays_for(3) and wait_until(lambda: doing(app)[0] == "on") and not laptop.may_click,
          doing(app))

    app.ask("Control", "on")
    wait_until(kde_asks, 10)
    check("the picture does not wait for the answer",
          wait_until(lambda: laptop.may_click and doing(app)[0] == "on") and kde_asks(), doing(app))
    place = mouse()
    laptop.use_the_hand([["move", 300, 200]])
    user.type(ENTER)
    check("after a yes, the question is gone", wait_until(lambda: not kde_asks()))
    check("and the switch stays on", stays_for(2) and app.desk()["control"])
    check("what the second laptop did before that does not count", mouse() == place, mouse())
    laptop.use_the_hand([["move", 30, 20]])
    check("but what it does now", wait_until(lambda: mouse() != place, 3), mouse())
    app.ask("Turn", "1", "off")
    wait_until(lambda: extra_screen(1) is None)
    app.ask("Turn", "1", "on")
    wait_until(lambda: doing(app)[0] == "on", 25)
    time.sleep(3)
    check("the next time, KDE does not ask again", laptop.may_click and not kde_asks())
    app.ask("Control", "off")
    wait_until(lambda: not laptop.may_click, 10)
    user.go()


def kde_asks():
    """True when KDE's question is there and has the keyboard."""
    return KDE in tell_kwin("print(workspace.activeWindow ? workspace.activeWindow.resourceClass : null);")


def check_control(app, laptop):
    """The user of the second laptop clicks into a text field on the extra screen and types there."""
    question = Question()
    hello = [*(["move", *way] for way in question.way), ["button", 272, True], ["button", 272, False],
             *(["key", code, down] for code in (35, 23, 28) for down in (True, False))]
    laptop.use_the_hand(hello)
    check("without the switch, nobody can click from there", question.answer(2) is None and not laptop.may_click)

    app.allow_control(f"{whole_desktop.ID}.Laptop1")
    before = sessions()
    app.ask("Control", "on")
    check("the window knows the switch", app.desk()["control"] is True)
    check("the second laptop hears that it may click", wait_until(lambda: laptop.may_click, 10))
    time.sleep(1)
    laptop.use_the_hand(hello)
    check("then a click and some keys arrive in the right place", question.answer(5) == "hi")
    question.close()

    own = next(x for name, x in screens().items() if whole_desktop.ID not in name)
    laptop.use_the_hand([["move", -1920, 0]])
    check("the mouse goes on to the main screen", wait_until(lambda: own <= mouse()[0] < own + 1920, 2), mouse())

    end_in_kde(sessions() - before)
    check("ending it in KDE turns the switch off", wait_until(lambda: not app.desk()["control"], 10))
    check("the second laptop hears that", wait_until(lambda: not laptop.may_click, 10))
    check("but the screen stays", stays_for(2) and wait_until(lambda: doing(app)[0] == "on"), doing(app))


def sessions():
    """What KDE lets apps do at the moment."""
    tree = subprocess.run(["busctl", "--user", "--list", "tree", KDE], capture_output=True, text=True, check=False)
    return set(re.findall(r"/\S+/session/\S+/\S+", tree.stdout))


def end_in_kde(paths):
    """Does the same as a click on KDE's own icon."""
    for path in paths:
        subprocess.run(["busctl", "--user", "call", KDE, path, "org.freedesktop.impl.portal.Session", "Close"],
                       check=False)


def check_a_break(app, laptop):
    """The Wi-Fi breaks for some seconds. The screen and the windows on it have to stay, and the picture goes on."""
    laptop.vanish()
    check("the extra screen stays while the Wi-Fi is broken", stays_for(8), screens())
    before, started = laptop.pictures, time.monotonic()
    laptop.come_back()
    check("the picture goes on without a change on the screen", wait_until(lambda: laptop.pictures > before, 10),
          f"(after {time.monotonic() - started:.1f} s)")

    # A laptop that was turned off does not come back in a moment, so nobody has to wait for it
    laptop.leave()
    check("a goodbye ends it at once", wait_until(lambda: extra_screen(1) is None, 3), screens())

    # KDE has never seen this set of screens before, and by itself it puts every extra screen on the right
    check("the other laptop is still on its side", wait_until(lambda: places() == (None, 0), 5), screens())
    wait_until(lambda: doing(app)[0] == "waiting")
    laptop.come_back()
    check("it can come back later", wait_until(lambda: app.laptop(1)["doing"] == "on", 40), app.laptop(1))


def stays_for(seconds):
    """True when the first laptop's extra screen is there all the time."""
    end = time.monotonic() + seconds
    while extra_screen(1) is not None:
        if time.monotonic() > end:
            return True
    return False


def check_a_monitor(app):
    """KDE puts a new monitor on the right of all the others, also of the extra ones."""
    wait_until(lambda: places() == (3840, 0))

    # The app still looks for some seconds if all screens are in the right place. Nobody is that fast with a cable.
    time.sleep(3)
    plug_in_a_monitor(app)
    check("a new monitor is right beside the main screen", wait_until(lambda: in_line() == [2, "own", "monitor", 1]),
          screens())
    pull_out_the_monitor()
    check("without it there is no hole", wait_until(lambda: in_line() == [2, "own", 1]), screens())


def in_line():
    """All screens from left to right, or nothing when there is a hole between them."""
    found = [(x, "monitor" if name.endswith("Monitor") else int(name[-1]) if whole_desktop.ID in name else "own")
             for name, x in screens().items()]

    # Two screens can have the same place for a moment
    found.sort(key=lambda screen: screen[0])
    return [who for _x, who in found] if [x for x, _who in found] == [1920 * at for at in range(len(found))] else []


def check_sides(app):
    check("one is on the right, the other one on the left", wait_until(lambda: places() == (3840, 0)), screens())
    app.ask("Move", "1", "left")
    app.ask("Move", "2", "right")
    check("both can change their sides", wait_until(lambda: places() == (0, 3840)), screens())
    app.ask("Move", "2", "left")
    check("both can stand on the same side", wait_until(lambda: places() == (1920, 0)), screens())
    check("the window knows their sides", [app.laptop(number)["side"] for number in (1, 2)] == ["left", "left"])


def check_switches(app):
    app.ask("Turn", "2", "off")
    check("a switch turns one laptop off", wait_until(lambda: doing(app) == ["on", "off"]), doing(app))
    check("the other one is where it was", wait_until(lambda: places() == (0, None)), screens())
    app.ask("Turn", "2", "on")
    check("and on again", wait_until(lambda: doing(app) == ["on", "on"], 25), doing(app))
    check("on its side", wait_until(lambda: places() == (1920, 0)), screens())
    app.run("toggle")
    check("the keys turn all of them off", wait_until(lambda: doing(app) == ["off", "off"]), doing(app))
    app.run("toggle")
    check("and all of them on", wait_until(lambda: doing(app) == ["on", "on"], 25), doing(app))


def check_a_crash_of_kde(app, kitchen):
    """A crash also ends the sharing, but it is not the user who did that. PipeWire brings the pictures."""
    parts = {"KDE": ["xdg-desktop-portal-kde"], "PipeWire": ["pipewire", "wireplumber"]}
    app.allow_control(*(f"{whole_desktop.ID}.Laptop{number}" for number in (1, 2)))
    app.ask("Control", "on")
    wait_until(lambda: kitchen.may_click, 10)

    # On some older systems, the portal hangs after a crash of PipeWire. Then no app can share a screen anymore.
    if kde_version() < (6, 8):
        del parts["PipeWire"]
    for name, programs in parts.items():
        crash(*programs)
        check(f"a crash of {name} takes the screens away", wait_until(lambda: places() == (None, None)), screens())
        check("and they come back by themselves",
              wait_until(lambda: None not in places() and doing(app) == ["on", "on"], 40), screens())
    check("the second laptops may still click", wait_until(lambda: kitchen.may_click, 10) and app.desk()["control"])


def check_the_camera():
    """PipeWire also has the pictures of the camera. Nobody may ever get them when an extra screen is gone."""
    camera = subprocess.Popen([sys.executable, "-B", f"{HERE}/camera.py"])
    time.sleep(2)
    pipeline.prepare()
    processor = next(encoder for encoder in encoders.ENCODERS if encoder.name == "processor")
    recorder, out = encoders.capture(processor, (1920, 1080), 99999)

    # PipeWire's part only stops after half a minute here. The real app does not wait for it, and starts again.
    pipeline._give_up = lambda: None
    check("a recorder without a screen gets no picture", not pipeline.works([recorder, out]))
    check("but another recorder gets the camera then", pipeline.works(["pipewiresrc path=99999", out]))
    camera.kill()


def check_stopping_in_kde(app):
    """KDE has its own icon to stop sharing. That is the same as our switches."""
    end_in_kde(sessions())
    check("stopping it in KDE turns it off", wait_until(lambda: doing(app) == ["off", "off"]), doing(app))
    sign_in_again()
    time.sleep(3)
    check("and it stays off after signing in", wait_until(lambda: doing(app) == ["off", "off"]), doing(app))
    app.run("toggle")
    check("until the user turns it on", wait_until(lambda: doing(app) == ["on", "on"], 25), doing(app))


def check_modes(app):
    """This laptop shares. The user types a code to receive instead, but nobody has that code."""
    check("this laptop shares", app.desk()["page"] == "share")
    app.ask("Join", "K7QM-2XRD-9HTB")
    check("the window comes back to a typed code", app.desk()["page"] == "receive")
    check("a typed code does not stop the sharing yet", stays_for(3) and doing(app)[:2] == ["on", "on"], doing(app))
    app.ask("Cancel")
    check("and it can be taken back", wait_until(lambda: doing(app) == ["on", "on"]), doing(app))

    # A laptop that is paired in both ways, and a user who changes the mode quickly. Only the last click counts.
    # It cannot really receive here, because the pretend laptops are on this computer and use its port.
    app.ask("Join", "K7QM-2XRD-9HTB")
    write(settings_of(3), '{"role": "second", "name": "study"}')
    for number, on in (("3", "on"), ("1", "on"), ("3", "on")):
        app.ask("Turn", number, on)
        time.sleep(0.7)
    check("a quick change leaves only one mode on", wait_until(lambda: places() == (None, None)) and
          [it == "off" for it in doing(app)] == [True, True, False], doing(app))
    app.ask("Remove", "3")
    app.run("toggle")
    check("the other mode comes back", wait_until(lambda: doing(app) == ["on", "on"], 25), doing(app))


def check_a_problem(app):
    """Somebody has made a mistake in the settings of a laptop. The switch still has to work."""
    path = settings_of(2)
    with open(path, encoding="utf-8") as file:
        settings = file.read()
    app.ask("Turn", "2", "off")
    wait_until(lambda: extra_screen(2) is None)
    write(path, '{"max_mbit": "a lot"}')
    app.ask("Turn", "2", "on")
    check("a mistake in the settings is explained", wait_until(lambda: "a lot" in app.laptop(2)["text"]), app.laptop(2))
    app.ask("Turn", "2", "off")
    check("a laptop with a problem can be turned off", wait_until(lambda: doing(app) == ["on", "off"]), doing(app))
    app.ask("Turn", "2", "on")
    wait_until(lambda: doing(app) == ["on", "problem"])
    app.run("toggle")
    write(path, settings)
    app.run("toggle")
    check("and the keys bring both back", wait_until(lambda: doing(app) == ["on", "on"], 25), doing(app))


def check_signing_in(app):
    sign_in_again()
    check("after signing in, everything is there again", wait_until(lambda: doing(app) == ["on", "on"], 25), doing(app))
    app.ask("Turn", "1", "off")
    app.ask("Autostart", "off")
    check("the window knows that the app does not start by itself", app.desk()["autostart"] is False)
    sign_in_again()
    time.sleep(3)
    check("then nothing of it runs after signing in", app.desk() is None and places() == (None, None), screens())
    app.run()
    check("opening the app starts it, and what was on is on", wait_until(lambda: doing(app) == ["off", "on"], 25),
          doing(app))
    sign_in_again()
    app.run("toggle")
    check("the keys start it too", wait_until(lambda: doing(app) == ["on", "on"], 25), doing(app))
    app.ask("Autostart", "on")
    sign_in_again()
    check("and it can start by itself again", wait_until(lambda: doing(app) == ["on", "on"], 25), doing(app))


def check_a_broken_window(app):
    """A new version of KDE may break the window one day. The screens and the keys must not need it."""
    path = f"{FOLDER}/app/laptop_second_screen/window/service.py"
    with open(path, encoding="utf-8") as file:
        good = file.read()
    write(path, "raise RuntimeError('KDE has changed')")
    sign_in_again()
    check("without the window, the screens still come", wait_until(lambda: None not in places(), 25), screens())
    app.run("toggle")
    check("and the keys turn them off", wait_until(lambda: places() == (None, None)) and not app.desk(), screens())
    write(path, good)
    app.run("toggle")
    check("a repaired window knows everything again", wait_until(lambda: doing(app) == ["on", "on"], 25), doing(app))


def check_removing(app):
    app.ask("Remove", "1")
    check("a removed laptop is gone", wait_until(lambda: not app.laptop(1)["name"] and places()[0] is None), screens())
    result = app.run("remove")
    folders = [os.environ[name] for name in ("XDG_CONFIG_HOME", "XDG_STATE_HOME", "XDG_DATA_HOME")]
    left = [f"{path}/{name}" for folder in folders for path, folders, files in os.walk(folder)
            for name in folders + files if "econd" in name]
    check("removing the app takes everything out", result.returncode == 0 and not left and len(screens()) == 1,
          "\n".join([result.stderr, *left]))


def doing(app):
    """What both laptops are doing. Empty when the app does not run."""
    return [laptop["doing"] for laptop in (app.desk() or {"laptops": []})["laptops"]]


def settings_of(number):
    return f"{os.environ['XDG_CONFIG_HOME']}/laptop-second-screen/laptop-{number}/settings.json"


def write(path, text):
    with open(path, "w", encoding="utf-8") as file:
        file.write(text)


def windows():
    return json.loads(tell_kwin("print(JSON.stringify(workspace.windowList().map(window => window.caption)));"))


def places():
    """Where the extra screens of both laptops start."""
    return extra_screen(1), extra_screen(2)


if __name__ == "__main__":
    if not FOLDER:
        sys.exit(None if run_inside(__file__) else "NOT PASSED")
    import whole_desktop
    from user import ENTER, ESCAPE, User
    from whole_desktop import (
        Question,
        crash,
        extra_screen,
        mouse,
        plug_in_a_monitor,
        pull_out_the_monitor,
        screens,
        sign_in_again,
        wait_until,
    )

    from laptop_second_screen import __version__
    from laptop_second_screen.dbus import kde_version
    from laptop_second_screen.network import pairing
    from laptop_second_screen.network.link import HAND, Link
    from laptop_second_screen.video import encoders, pipeline
    try:
        run_checks(whole_desktop.start())
    except Exception:
        traceback.print_exc(file=sys.stdout)
        print(*whole_desktop.App(None).log(), sep="\n")
    finally:
        whole_desktop.stop()
