"""Plays somebody who sits in front of an invisible desktop, with a mouse and a keyboard."""
import os
import sys
import time
from types import SimpleNamespace

sys.path.insert(0, f"{os.path.dirname(os.path.abspath(__file__))}/../..")
from laptop_second_screen.dbus import session_bus
from laptop_second_screen.main_laptop.hand import ask_kde
from laptop_second_screen.main_laptop.libei import Devices
from laptop_second_screen.main_laptop.portal import Session

LEFT_BUTTON = 0x110
ESCAPE, ENTER = "\x1b", "\n"
KEYS = {"h": 35, "i": 23, ENTER: 28, ESCAPE: 1}


class User:
    def __init__(self, app):
        # KDE does not know this program, and for such ones the name is empty
        app.allow_control("")
        self._session = Session(session_bus(), "RemoteDesktop", "let me click", lambda: None)
        nobody = SimpleNamespace(recall=lambda name: "", remember=lambda name, text: None)
        self._devices = Devices()
        self._devices.connect(ask_kde(self._session, nobody))

    def move(self, x, y):
        """Moves the mouse this far."""
        self._do("move", x, y)

    def click(self):
        self._do("button", LEFT_BUTTON, True)
        self._do("button", LEFT_BUTTON, False)

    def type(self, text):
        for letter in text:
            self._do("key", KEYS[letter], True)
            self._do("key", KEYS[letter], False)

    def go(self):
        self._devices.close()
        self._session.close()

    def _do(self, what, *values):
        self._devices.look()
        getattr(self._devices, what)(*values)
        time.sleep(0.05)
