"""Runs the real second laptop code in an invisible KDE desktop and sends it real pictures.

    python3 tests/real/picture_check.py

It takes about 15 seconds. You see nothing of it, and it does not touch your settings or a running second screen.
It needs a graphics chip that can show full colour H.265 video.
"""
import contextlib
import gc
import glob
import os
import re
import secrets
import socket
import subprocess
import sys
import threading
import time
import traceback
from types import SimpleNamespace

from invisible_desktop import FOLDER, look, passed, run_inside, tell_kwin

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, f"{HERE}/../..")

from laptop_second_screen import APP_ID, STOP  # noqa: E402
from laptop_second_screen.laptops import Laptop  # noqa: E402
from laptop_second_screen.network import finder  # noqa: E402
from laptop_second_screen.second_laptop import picture as picture_window  # noqa: E402
from laptop_second_screen.second_laptop import service  # noqa: E402
from laptop_second_screen.setup import install, services  # noqa: E402

# Every picture from the encoder begins with these bytes
PICTURE_START = b"\0\0\0\1\x46"
MAIN_LAPTOP = Laptop(1)
FAILED = []


def check(name, good, detail=""):
    print(f"{'ok  ' if good else 'FAIL'}  {name} {detail}", flush=True)
    if not good:
        FAILED.append(name)


def run_checks():
    # Write down everything that the picture's window tells KWin
    os.dup2(os.open(f"{FOLDER}/trace", os.O_WRONLY | os.O_CREAT, 0o600), 2)

    # Use another port and stay quiet on the network, because a real second screen may be running
    with socket.create_server(("", 0)) as free:
        finder.PORT = free.getsockname()[1]
    service.Announcement = lambda: SimpleNamespace(look_after=lambda: None)
    picture_window._stay_awake = lambda bus: None
    MAIN_LAPTOP.save_key(secrets.token_bytes(32))
    MAIN_LAPTOP.save(role="second")
    services.add(MAIN_LAPTOP)

    os.environ["WAYLAND_DEBUG"] = "client"
    threading.Timer(1, act_as_main_laptop).start()
    service.run(MAIN_LAPTOP)
    del os.environ["WAYLAND_DEBUG"]

    check_removing()
    if not FAILED:
        passed()


def act_as_main_laptop():
    """Runs in its own thread, while the real second laptop code runs in the main one."""
    try:
        check_after_signing_in()
        check_a_break()
        check_while_working()
        check_deleted_desktop()
        check_signing_out()
        check_memory_comes_back()
    except Exception as error:
        check("no errors", False, repr(error))
    finally:
        STOP.set()


def check_after_signing_in():
    link, hello = connect()
    check("the second laptop tells its screen size", hello["screen"] == [1920, 1080], hello["screen"])
    pictures = stored_pictures()
    link.send(pictures.pop(0), 1)
    time.sleep(1.5)

    # One change and then a still screen. Is the change there without waiting for the next one?
    slowest, missing = 0.0, 0
    for picture in pictures[:12]:
        before, started = drawn(), time.monotonic()
        link.send(picture, 1)
        while drawn() == before and time.monotonic() - started < 1:
            time.sleep(0.004)
        missing += drawn() == before
        slowest = max(slowest, time.monotonic() - started)
        time.sleep(0.2)
    check("every change is drawn at once", not missing, f"({missing} missing, slowest {slowest * 1000:.0f} ms)")

    desktop, window = look(APP_ID)
    check("the picture's desktop comes up", desktop["current"] == "Second screen", desktop["current"])
    check("the picture is only on that desktop", window.get("desktops") == ["Second screen"])
    check("the picture fills the screen", window.get("full") and window.get("size") == [1920, 1080], window.get("size"))
    check("the picture is not in the task bar", window.get("hidden"))

    # KDE's panel and its start menu are in layer 3, too. There, the one that comes last is above the others.
    check("the picture covers the panel, but not the start menu", window.get("layer") == 3, window.get("layer"))
    link.close()


def check_a_break():
    """The Wi-Fi breaks for some seconds. The last picture has to stay, and then the new ones have to replace it."""
    time.sleep(3)
    check("the picture stays while the Wi-Fi is broken", pictures_on_screen() == 1, pictures_on_screen())
    before = drawn()
    link, _hello = connect()
    link.send(stored_pictures()[0], 1)
    seen = [pictures_on_screen() for _ in range(12)]
    check("the desktop behind it never shows up", min(seen) > 0, seen)
    check("only the new picture is left", seen[-1] == 1 and drawn() > before, seen)

    # A main laptop that was turned off does not come back in a moment, so nobody has to look at an old picture
    link.leave()
    time.sleep(1)
    check("a goodbye takes the picture away at once", pictures_on_screen() == 0, pictures_on_screen())


def check_while_working():
    """The user works in another window on another desktop when the main laptop connects again."""
    tell_kwin('workspace.currentDesktop = workspace.desktops.find(d => d.name !== "Second screen");')
    other = subprocess.Popen(["kdialog", "--msgbox", "another window"], stderr=subprocess.DEVNULL)
    time.sleep(1.5)
    link, _hello = connect()
    for picture in stored_pictures()[:10]:
        link.send(picture, 1)
        time.sleep(0.03)
    time.sleep(1)

    desktop, window = look(APP_ID)
    check("the desktop in use stays", desktop["current"] != "Second screen", desktop["current"])
    check("the window in use keeps the keyboard", desktop["active"].endswith("kdialog"), desktop["active"])
    check("the picture went to its own desktop", window.get("desktops") == ["Second screen"])
    check("there is only one desktop for it", desktop["all"].count("Second screen") == 1, desktop["all"])

    before = drawn()
    tell_kwin('workspace.currentDesktop = workspace.desktops.find(d => d.name === "Second screen");')
    time.sleep(0.7)
    check("the newest picture is there after going to it", drawn() > before)
    other.kill()
    link.close()


def check_deleted_desktop():
    """The user has deleted the picture's desktop. Without a new one, the picture would cover all the others."""
    tell_kwin('workspace.removeDesktop(workspace.desktops.find(d => d.name === "Second screen"));')
    time.sleep(0.5)
    link, _hello = connect()
    link.send(stored_pictures()[0], 1)
    time.sleep(1)
    desktop, window = look(APP_ID)
    check("a deleted desktop comes back", desktop["all"] == ["Desktop 1", "Second screen"], desktop["all"])
    check("the picture is on the new one", window.get("desktops") == ["Second screen"], window.get("desktops"))
    link.close()


def check_signing_out():
    """When the user signs out, KDE closes every window. It waits for minutes when one of them stays open."""
    link, _hello = connect()
    link.send(stored_pictures()[0], 1)
    time.sleep(1)

    # KEEP this shorter than link.SILENCE. After that time, a quiet connection ends by itself, and the window with it.
    close_all = ["busctl", "--user", "--timeout=2", "call", "org.kde.KWin", "/Session", "org.kde.KWin.Session",
                 "closeWaylandWindows"]
    answer = subprocess.run(close_all, capture_output=True, text=True, check=False)
    check("KDE can sign out while the picture is there", answer.stdout == "b true\n", answer.stderr.strip())
    link.close()

    # The same while the last picture waits for the main laptop
    link, _hello = connect()
    link.send(stored_pictures()[0], 1)
    time.sleep(1)
    link.close()
    time.sleep(1)
    answer = subprocess.run(close_all, capture_output=True, text=True, check=False)
    check("KDE can also sign out after a break", answer.stdout == "b true\n", answer.stderr.strip())


def check_memory_comes_back():
    """Every connection needs about 120 MB of graphics memory. After the connection, all of it has to be free again."""
    # Python's own clean-up would hide a mistake here. In the real app it runs so rarely that the memory fills up.
    time.sleep(1)
    gc.collect()
    gc.disable()
    before = graphics_memory()
    for _ in range(5):
        link, _hello = connect()
        for picture in stored_pictures()[:5]:
            link.send(picture, 1)
            time.sleep(0.03)
        time.sleep(0.4)
        link.close()
    time.sleep(1)
    during = graphics_memory()
    link, _hello = connect()
    link.leave()
    time.sleep(2)
    after = graphics_memory()
    check("a break only keeps the last picture", during < before + 150, f"{during} MB")
    check("graphics memory is free again after 5 connections", after < before + 30, f"{before} MB, then {after} MB")


def graphics_memory():
    """How much this program uses, in MB. Each open graphics connection has its own number."""
    # Linux writes no unit behind plain bytes
    clients, units = {}, {"": 1, "KiB": 2 ** 10, "MiB": 2 ** 20}
    for path in glob.glob("/proc/self/fdinfo/*"):
        with contextlib.suppress(OSError), open(path, encoding="ascii") as file:
            facts = dict(line.split(":", 1) for line in file if ":" in line)
            if "drm-resident-system0" in facts:
                number, _, unit = facts["drm-resident-system0"].strip().partition(" ")
                clients[facts["drm-client-id"]] = int(number) * units[unit]
    return sum(clients.values()) // 2 ** 20


def check_removing():
    install.remove()
    desktop, _window = look(APP_ID)
    left = [name for _, _, names in os.walk(FOLDER) for name in names if APP_ID in name and not name.endswith(".shown")]
    with open(f"{os.environ['XDG_CONFIG_HOME']}/kwinrulesrc", encoding="utf-8") as file:
        rule = f"[{APP_ID}]" in file.read()
    check("removing the app takes everything out", desktop["all"] == ["Desktop 1"] and not left and not rule, left)


def connect():
    """Does what the main laptop does before it sends pictures."""
    link, end = None, time.monotonic() + 15
    while not link and time.monotonic() < end:
        link = finder.connect("127.0.0.1", MAIN_LAPTOP.key())
        time.sleep(0.2)
    hello = link.next_message(5)
    link.send({"kind": "h265-444", "name": "study", "size": [1920, 1080], "control": True})
    link.next_message(5)
    return link, hello


def stored_pictures():
    """Pictures of a moving ball from the real encoder, stored because not every chip can make them."""
    with open(f"{HERE}/pictures.h265", "rb") as file:
        return [PICTURE_START + rest for rest in file.read().split(PICTURE_START)[1:]]


def pictures_on_screen():
    """How many windows with a picture there are."""
    return sum(window["name"] == APP_ID for window in look(APP_ID)[0]["windows"])


def drawn():
    """How many pictures the window has given to KWin so far."""
    with open(f"{FOLDER}/trace", encoding="utf-8", errors="replace") as trace:
        return len(re.findall(r"-> wl_surface[@#]\d+\.attach\(wl_buffer[@#]\d+", trace.read()))


if __name__ == "__main__":
    if FOLDER:
        try:
            run_checks()
        except Exception:
            # Errors would go into the trace file, where nobody sees them
            traceback.print_exc(file=sys.stdout)
    elif not run_inside(__file__):
        sys.exit("NOT PASSED")
