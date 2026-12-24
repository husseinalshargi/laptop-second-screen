"""Plays a monitor for window_check.py. For KDE, the new screen of another app is the same as one that is plugged in."""
import sys
from types import SimpleNamespace

from gi.repository import GLib

# This runs with the copy of the app that is in the invisible desktop
sys.path.insert(0, sys.argv[1])
from laptop_second_screen.dbus import session_bus
from laptop_second_screen.laptops import Laptop
from laptop_second_screen.main_laptop.extra_screen import ExtraScreen

ExtraScreen(Laptop(sys.argv[2]), session_bus()).open([1920, 1080], SimpleNamespace(beat=lambda: None))
GLib.MainLoop().run()
