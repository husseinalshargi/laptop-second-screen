"""Brings the laptop that version 0.1 was paired with into the new form, so nobody has to pair again.

This file can go when nobody has version 0.1 anymore.
"""
import os
import subprocess
from contextlib import suppress

from gi.repository import GLib

from .. import APP_ID, settings
from ..dbus import call, session_bus, wait_for
from ..files import CONFIG, forget, recall, remember
from ..laptops import all_laptops, new_laptop
from .placing import MENU, SERVICE, run


def bring_over():
    if not os.path.exists(f"{CONFIG}/secret"):
        return
    old = settings.load(f"{CONFIG}/settings.json")
    with open(f"{CONFIG}/secret", encoding="ascii") as file:
        key = bytes.fromhex(file.read())

    # It is already there when this was interrupted the last time
    laptop = next((laptop for laptop in all_laptops() if laptop.key() == key), None) or new_laptop()
    laptop.save_key(key)

    # The other laptop tells its real name when they meet
    laptop.save(role=old["role"], side=old["side"], max_mbit=old["max_mbit"], name="The other laptop")
    laptop.remember("address", recall("address"))

    # In that version, the app had only this one service
    was_on = subprocess.run(["systemctl", "--user", "--quiet", "is-enabled", SERVICE], check=False).returncode == 0
    laptop.switch(was_on)
    remember(f"before-{old['role']}", recall("before"))

    # KEEP this before the new menu entry is there. KDE has to forget the old one first,
    # or Meta+Shift+P opens the window until the next sign-in and does not turn anything on or off.
    with suppress(FileNotFoundError):
        os.remove(f"{MENU}/{APP_ID}.desktop")
    run("kbuildsycoca6")
    wait_for(lambda: not _kde_knows_the_keys(), 5)

    # Now the old files can go
    for name in ("before", "role", "permission", "address", "encoder", "placed", "lock"):
        forget(name)
    for name in ("secret", "settings.json"):
        with suppress(FileNotFoundError):
            os.remove(f"{CONFIG}/{name}")


def _kde_knows_the_keys():
    entry = f"/component/{APP_ID.replace('.', '_')}_desktop"
    try:
        return call(session_bus(), "org.kde.kglobalaccel", entry, "org.kde.kglobalaccel.Component", "isActive")
    except GLib.Error:
        return False
