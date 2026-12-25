"""The services: one for the app, one for its window while that is open, and one for each paired laptop."""
import os
import subprocess
from contextlib import suppress

from .. import APP_ID
from ..dbus import notify
from ..files import recall, remember
from ..kde import changes
from ..laptops import all_laptops
from ..settings import SetupProblem
from ..status import runs
from .placing import MENU, SERVICE, SERVICES, place, run, systemctl

# KEEP this name in this form. System Monitor then counts the window as a part of the app.
WINDOW = f"app-{APP_ID}@window.service"


def start():
    """Starts the app's service, and that one starts every laptop that is on."""
    systemctl("start", SERVICE)


def start_laptops():
    for laptop in all_laptops():
        if laptop.is_on():
            # A problem with one of them must not keep the others away
            with suppress(SetupProblem):
                systemctl("--no-block", "start", laptop.service)


def open_window():
    """Opens the window on its own, so it stays when this program or the terminal ends."""
    start()

    # Plasma does nothing when the window is open already, maybe behind others. So close that one first.
    close_window()
    command = ["systemd-run", "--user", "--quiet", "--collect", f"--unit={WINDOW}"]

    # KDE gives this to a program that the user has started, and then lets its window come to the front
    if "XDG_ACTIVATION_TOKEN" in os.environ:
        command.append("--setenv=XDG_ACTIVATION_TOKEN")
    subprocess.run([*command, "plasmawindowed", APP_ID], capture_output=True, check=False)


def close_window():
    subprocess.run(["systemctl", "--user", "stop", WINDOW], capture_output=True, check=False)


def starts_with_desktop():
    """The user can switch this off in the settings."""
    return recall("autostart") != "no"


def start_with_desktop(wanted):
    """Lets the app start when the user signs in, or not. It does not start or stop anything now."""
    remember("autostart", "yes" if wanted else "no")
    systemctl("enable" if wanted else "disable", SERVICE)


def let_others_click(allowed):
    """If the second laptops may click and type here. KDE also asks the user before it allows that."""
    remember("control", "yes" if allowed else "no")
    for laptop in all_laptops():
        if laptop.role() == "main":
            use_new_settings(laptop)


def add(laptop):
    """Starts the service of a laptop that was just paired."""
    changes.make(laptop.role())
    write(laptop)
    tell_everybody()

    # This only waits for the other laptop. As long as nobody has typed the code, everything else goes on.
    _switch(laptop, True)


def write(laptop):
    """Writes the files of the service. It is fine to do this again, for example after the app has moved."""
    for template, path in _files(laptop).items():
        place(template, path, laptop.number)


def delete(laptop):
    """Forgets a laptop and everything that belongs to it. This goes on when a part of it is gone already."""
    for order in ("stop", "reset-failed"):
        with suppress(SetupProblem):
            systemctl(order, laptop.service)
    for path in _files(laptop).values():
        with suppress(FileNotFoundError):
            os.remove(path)
    laptop.delete()
    tell_everybody()

    # Take back what the app changed in KDE, but only what no other laptop needs.
    # With a mistake in its settings, nobody knows what a laptop needs.
    needed = {other.role() for other in all_laptops()}
    if "" not in needed:
        for role in {"main", "second"} - needed:
            changes.take_back(role)


def mode():
    """What this laptop does: "main" shares its screen, and "second" receives one. It never does both at once."""
    roles = [role for laptop in all_laptops() if (role := laptop.role())]
    last = recall("mode") or "main"
    return last if last in roles or not roles else roles[0]


def choose(wanted):
    """Changes what this laptop does. The laptops of the other mode go off, but they stay paired."""
    remember("mode", wanted)
    for laptop in all_laptops():
        if laptop.role() not in (wanted, "") and laptop.is_on():
            _switch(laptop, False)


def turn(laptop, on):
    """Turns a laptop on or off. It stays that way after a restart. Nobody has to wait until it is done."""
    if on:
        choose(laptop.role() or mode())
    _switch(laptop, on)


def _switch(laptop, on):
    laptop.switch(on)
    systemctl("--no-block", "start" if on else "stop", laptop.service)


def use_new_settings(laptop):
    """Lets a laptop that is on use its new settings at once. It only takes a second, and the screen stays."""
    with suppress(SetupProblem):
        # KEEP this signal. When it comes before the service is ready, the service ends, and systemd starts it again.
        # After a SIGHUP, systemd would think that everything is fine.
        systemctl("kill", "--kill-whom=main", "--signal=USR1", laptop.service)


def toggle():
    """Turns all laptops of the current mode off, or all of them on when none is on."""
    laptops = [laptop for laptop in all_laptops() if laptop.role() in (mode(), "")]
    if not laptops:
        notify("There is no second screen yet", "Open the app and add a laptop.")
        return
    on = not any(runs(laptop) for laptop in laptops)
    for laptop in laptops:
        turn(laptop, on)

    # The icon in the bar shows it, also when the app does not start with the desktop.
    # KEEP this last and free of errors. The keys have to work even when a new KDE has broken the window.
    with suppress(SetupProblem):
        start()
    if on:
        notify("Second screen is on", "It appears when both laptops are on.")
    else:
        notify("Second screen is off", "It stays off until you turn it on again.")


def tell_everybody():
    """Lets KDE and systemd read the files again."""
    run("kbuildsycoca6")
    systemctl("daemon-reload")


def _files(laptop):
    return {"laptop.service": f"{SERVICES}/{laptop.service}", "laptop.desktop": f"{MENU}/{laptop.id}.desktop"}
