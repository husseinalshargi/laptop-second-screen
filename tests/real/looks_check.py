"""Opens the window in this system's version of KDE, shows it every situation, and sees if it complains about anything.

    python3 tests/real/looks_check.py

It takes about 20 seconds and needs no screen. It has its own message bus, where a stand-in plays the app's service.
"""
import json
import os
import re
import subprocess
import sys
import tempfile
import time

from gi.repository import Gio, GLib
from invisible_desktop import BUS

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, f"{HERE}/../..")

from laptop_second_screen import APP_ID  # noqa: E402
from laptop_second_screen.setup.install import PLASMA, make_window  # noqa: E402
from laptop_second_screen.window.service import INTERFACE  # noqa: E402


def laptop(number, name, doing, side="right", role="main", text="What is going on"):
    return {"number": number, "role": role, "name": name, "side": side, "doing": doing, "text": text}


KITCHEN = laptop(1, "kitchen", "on", "left")
SITUATIONS = {
    "nobody is there yet": [],
    "a code is shown": [laptop(1, "", "waiting")],
    "one laptop": [KITCHEN],
    "one more code": [KITCHEN, laptop(2, "", "waiting")],
    "every kind of laptop": [KITCHEN, laptop(2, "attic", "off"), laptop(3, "a laptop with a long name", "waiting"),
                             laptop(4, "cellar", "problem", "left", text="The encoder did not answer in time"),
                             laptop(5, "garage", "asking")],
    "a laptop is gone": [KITCHEN, laptop(3, "study", "on")],
    "a code can be typed": [],
    "a code was typed": [laptop(1, "", "waiting", role="second")],
    "this is the second laptop": [laptop(1, "study", "on", role="second")],
    "the app does not run": None,
    "it runs again": [KITCHEN],
    "it was paired in both ways": [KITCHEN, laptop(2, "study", "off", role="second")],
}


class Service:
    """Answers the window like the app's service does."""

    def __init__(self, bus):
        self._bus, self._text, self._waiting = bus, "", []
        bus.register_object("/", Gio.DBusNodeInfo.new_for_xml(INTERFACE).interfaces[0], self._on_call, None, None)
        self._name = self._come()

    def _come(self):
        return Gio.bus_own_name_on_connection(self._bus, APP_ID, Gio.BusNameOwnerFlags.NONE, None, None)

    def show(self, laptops, page):
        """Shows the window something new, and returns true when the window has taken it. Without laptops it leaves."""
        if laptops is None:
            Gio.bus_unown_name(self._name)
            self._name = None
            while self._waiting:
                self._waiting.pop().return_dbus_error("org.freedesktop.DBus.Error.NoReply", "the service is gone")

            # The window must not ask again until the service is back
            wait(6)
            return not self._waiting
        self._name = self._name or self._come()
        code = "K7QM-2XRD-9HTB" if any(it["name"] == "" and it["role"] == "main" for it in laptops) else ""
        self._text = json.dumps({"page": page, "code": code, "keys": "Meta+Shift+P", "autostart": True,
                                 "quality": 25, "control": False, "version": "1.0", "laptops": laptops})
        self._answer()
        return wait(10, lambda: self._waiting)

    def _on_call(self, *call):
        method, arguments, invocation = call[-3], call[-2].unpack(), call[-1]
        if method != "Next":
            invocation.return_value(None)
            return
        self._waiting.append(invocation)
        if arguments[0] != self._text:
            self._answer()

    def _answer(self):
        while self._waiting:
            self._waiting.pop().return_value(GLib.Variant("(s)", (self._text,)))


def wait(seconds, ready=lambda: False):
    end = time.monotonic() + seconds
    while not ready() and time.monotonic() < end:
        GLib.MainContext.default().iteration(False)
        time.sleep(0.01)
    return bool(ready())


def run_on_an_own_bus():
    with tempfile.NamedTemporaryFile("w", suffix=".conf", encoding="utf-8") as config:
        config.write(BUS)
        config.flush()
        bus = ["dbus-run-session", f"--config-file={config.name}", "--"]
        return subprocess.run([*bus, sys.executable, "-B", os.path.abspath(__file__), "inside"], check=False).returncode


def main():
    with tempfile.TemporaryDirectory(prefix="laptop-second-screen-looks-") as home:
        os.environ |= {name: f"{home}/{name}" for name in ("XDG_DATA_HOME", "XDG_CONFIG_HOME", "XDG_CACHE_HOME")}
        os.environ |= {"QT_QPA_PLATFORM": "offscreen", "QT_FORCE_STDERR_LOGGING": "1", "LC_ALL": "C.UTF-8"}
        subprocess.run([*PLASMA, "--install", make_window(home)], check=True, stdout=subprocess.DEVNULL)
        service, failed = Service(Gio.bus_get_sync(Gio.BusType.SESSION)), []
        with open(f"{home}/log", "w+", encoding="utf-8") as log, \
             subprocess.Popen(["plasmawindowed", APP_ID], stdout=log, stderr=log) as window:
            for name, laptops in SITUATIONS.items():
                good = service.show(laptops, "receive" if "typed" in name or "second" in name else "share")

                # Let everything move to its new place
                wait(1.2)
                print("ok  " if good else "FAIL", name, flush=True)
                failed += [] if good else [name]
            window.terminate()
            log.seek(0)
            complaints = [line for line in log if re.search(rf"{APP_ID}/contents/|error when loading", line)]
    print("".join(complaints) or "ok   the window has no complaints")
    sys.exit("NOT PASSED" if failed or complaints else None)


if __name__ == "__main__":
    if "inside" in sys.argv:
        main()
    sys.exit(run_on_an_own_bus())
