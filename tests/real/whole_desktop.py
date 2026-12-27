"""Makes the invisible desktop complete, so that the whole app runs in it, with KDE's portal and real services.

The app in there is a copy with another ID, port and name on the network. So it never touches the app that you use.
"""
import glob
import json
import os
import random
import re
import shutil
import socket
import subprocess
import sys
import time
import uuid

from gi.repository import Gio, GLib
from invisible_desktop import FOLDER, tell_kwin

REPO = os.path.abspath(f"{os.path.dirname(os.path.abspath(__file__))}/../..")
REAL_ID = "io.github.husseinalshargi.LaptopSecondScreen"

# Every desktop has its own ID, so two checks at the same time do not stop each other's services
ID = f"{REAL_ID}Check{FOLDER[-8:]}"
APP = f"{FOLDER}/app/laptop-second-screen"
MONITOR = f"{ID}Monitor"

# The same for the port and the name on the network. The two desktops of the pair check get the same one.
PORT = int(os.environ.get("CHECK_PORT") or random.randint(17200, 17900))

# The real systemd runs the services, because KDE's portal reads the ID of an app from the name of its service.
# Their files go into a folder that Linux empties when you sign out.
# KEEP the line with "case" here, or a check could stop your real second screen.
RUN = f"/run/user/{os.getuid()}"
UNITS = f"{RUN}/systemd/user"
SYSTEMCTL = """#!/bin/sh
real() { XDG_RUNTIME_DIR=@RUN@ DBUS_SESSION_BUS_ADDRESS=unix:path=@RUN@/bus /usr/bin/systemctl --runtime "$@"; }
for service; do :; done
case $service in
  app-@ID@*) real "$@" ;;
  daemon-reload)
    rm -rf @UNITS@/app-@ID@*.service @UNITS@/app-@ID@*.service.d
    for file in "$XDG_CONFIG_HOME"/systemd/user/app-@ID@*.service; do
      [ -e "$file" ] || continue
      cp "$file" @UNITS@/
      mkdir "@UNITS@/${file##*/}.d"
      cp @FOLDER@/settings.conf "@UNITS@/${file##*/}.d/"
    done
    real "$@" ;;
esac
"""
# The app opens its window with systemd-run. Here the window just starts.
SYSTEMD_RUN = """#!/bin/sh
while [ "${1#-}" != "$1" ]; do shift; done
"$@" > /dev/null 2>&1 &
"""
SETTINGS = ("DBUS_SESSION_BUS_ADDRESS", "XDG_RUNTIME_DIR", "XDG_CONFIG_HOME", "XDG_STATE_HOME", "XDG_DATA_HOME",
            "XDG_CACHE_HOME", "XDG_CURRENT_DESKTOP", "XDG_SESSION_TYPE", "WAYLAND_DISPLAY", "PATH", "HOME",
            "KSCREEN_BACKEND_INPROCESS")
SYSTEMD = "org.freedesktop.systemd1"
STORE = "org.freedesktop.impl.portal.PermissionStore"
REAL_BUS = []
STARTED = []

# What KDE saves when the user allows an app to create a screen of 1920x1080
PERMISSION = bytes.fromhex(
    "000000040000000e006f0075007400700075007400730000000900000000010000000a000000000e00560069007200740075"
    "0061006c0000000c0072006500670069006f006e00000013000000000000000000ffffffffffffffff000000160076006900"
    "72007400750061006c00530069007a0065000000150000000780000004380000000e00770069006e0064006f007700730001"
    "00000000000019514c6973743c57696e646f77526573746f7265496e666f3e0000000000")


def start():
    """Starts everything and puts the copy of the app into its place. Returns the copy."""
    os.environ |= {"XDG_CURRENT_DESKTOP": "KDE", "XDG_SESSION_TYPE": "wayland", "HOME": FOLDER,
                   "KSCREEN_BACKEND_INPROCESS": "1"}
    _copy_app()
    bus = Gio.bus_get_sync(Gio.BusType.SESSION)
    _pass_on_what_systemd_says(bus)
    for name, *command in ((None, "pipewire"), (None, "wireplumber", "--profile=policy"),
                           (STORE, _program("xdg-permission-store")),
                           ("org.freedesktop.impl.portal.desktop.kde", _program("xdg-desktop-portal-kde")),
                           ("org.freedesktop.portal.Desktop", _program("xdg-desktop-portal"))):
        STARTED.append(_run(command))
        time.sleep(0.7)
        if name:
            wait_until(lambda name=name: _has_owner(bus, name))
    return App(bus)


class App:
    """The copy of the app in this desktop. It is used like the window uses it."""

    def __init__(self, bus):
        self._bus = bus

    def run(self, *words):
        return subprocess.run([sys.executable, "-sEB", APP, *words], capture_output=True, text=True, check=False,
                              timeout=60)

    def ask(self, method, *texts):
        question = GLib.Variant(f"({'s' * len(texts)})", texts) if texts else None
        return self._bus.call_sync(ID, "/", ID, method, question, None, 0, 20000, None).unpack()

    def desk(self):
        """What the window shows, or None as long as nobody answers."""
        return json.loads(self.ask("Next", "")[0]) if _has_owner(self._bus, ID) else None

    def laptop(self, number):
        """What the window shows about one laptop. Without this laptop, everything is empty."""
        nothing = dict.fromkeys(("name", "doing", "side", "text"))
        return next((laptop for laptop in self.desk()["laptops"] if laptop["number"] == number), nothing)

    def allow_screen(self, number, asks=""):
        """Does what the user does in KDE's window: allows the extra screen for this laptop."""
        token = str(uuid.uuid4())
        permission = GLib.Variant("(suv)", ("KDE", 1, GLib.Variant("ay", PERMISSION)))
        app = asks or f"{ID}.Laptop{number}"
        entry = GLib.Variant("(sbsa{sas}v)", ("screencast", True, token, {app: ["yes"]}, permission))
        self._bus.call_sync(STORE, "/org/freedesktop/impl/portal/PermissionStore", STORE, "Set", entry, None, 0, 3000,
                            None)
        self.remember(number, "permission", token)

    def allow_control(self, *app_ids):
        """Does what the user does in KDE's other window: only these apps may click and type."""
        allowed = {app_id: ["yes"] for app_id in app_ids}
        entry = GLib.Variant("(sbsa{sas}v)", ("kde-authorized", True, "remote-desktop", allowed, GLib.Variant("y", 0)))
        self._bus.call_sync(STORE, "/org/freedesktop/impl/portal/PermissionStore", STORE, "Set", entry, None, 0, 3000,
                            None)

    def remember(self, number, name, text):
        """Puts a fact into the memory of the app, as if it had found it out itself."""
        folder = f"{os.environ['XDG_STATE_HOME']}/laptop-second-screen/laptop-{number}"
        os.makedirs(folder, exist_ok=True)
        with open(f"{folder}/{name}", "w", encoding="utf-8") as file:
            file.write(text)

    def recall(self, number, name):
        """A fact that the app remembers about a laptop, or an empty text."""
        return self.fact(f"laptop-{number}/{name}")

    def fact(self, name):
        """A fact that the app remembers, or an empty text."""
        path = f"{os.environ['XDG_STATE_HOME']}/laptop-second-screen/{name}"
        if not os.path.exists(path):
            return ""
        with open(path, encoding="utf-8") as file:
            return file.read().strip()

    def log(self):
        """Everything that the app has said, without the news from systemd and from the graphics driver."""
        log = subprocess.run(["journalctl", "--user", "--output=short-precise", f"--unit=app-{ID}*"],
                             capture_output=True, text=True, check=False, env={**os.environ, "XDG_RUNTIME_DIR": RUN})
        noise = re.compile(r" systemd\[|DRM_IOCTL|output position")
        return [line for line in log.stdout.splitlines() if not noise.search(line)]

    def errors(self):
        """What went wrong in the app without anybody noticing it."""
        return [line for line in self.log() if re.search("Traceback|did not work|hangs", line)]


def plug_in_a_monitor(app):
    """Starts tests/real/monitor.py like an app of its own, because KDE only makes screens for apps that it knows."""
    app.allow_screen(9, MONITOR)
    program = f"{sys.executable} -sB {os.path.dirname(os.path.abspath(__file__))}/monitor.py {os.path.dirname(APP)} 9"
    texts = "[Desktop Entry]\nType=Application\nName=Monitor\nExec=true\n", f"[Service]\nExecStart={program}\n"
    for path, text in zip(_monitor_files(), texts, strict=True):
        with open(path, "w", encoding="utf-8") as file:
            file.write(text)
    for command in (["kbuildsycoca6"], ["systemctl", "--user", "daemon-reload"]):
        subprocess.run(command, capture_output=True, check=True)
    real_systemctl("start", f"app-{MONITOR}.service")


def pull_out_the_monitor():
    real_systemctl("stop", f"app-{MONITOR}.service")
    for path in _monitor_files():
        os.remove(path)


def _monitor_files():
    return (f"{os.environ['XDG_DATA_HOME']}/applications/{MONITOR}.desktop",
            f"{os.environ['XDG_CONFIG_HOME']}/systemd/user/app-{MONITOR}.service")


def screens():
    """The names of all screens and where they start."""
    answer = subprocess.run(["kscreen-doctor", "-j"], capture_output=True, text=True, check=False).stdout
    return {screen["name"]: screen["pos"]["x"] for screen in json.loads(answer)["outputs"]}


def extra_screen(number):
    """Where the extra screen of a laptop starts, or None when there is none."""
    return next((x for name, x in screens().items() if name.endswith(f"{ID}.Laptop{number}")), None)


def mouse():
    """Where the mouse is among all screens."""
    return tuple(json.loads(tell_kwin("print(JSON.stringify([workspace.cursorPos.x, workspace.cursorPos.y]));")))


def pointer_is_visible():
    """If somebody in front of the screen can see the mouse. Nothing else may move there."""
    return _photo(with_pointer=True) != _photo(with_pointer=False)


def _photo(with_pointer):
    """A small picture of the place where the mouse is. KWin sends it through a pipe."""
    x, y = mouse()
    ours, its = os.pipe()
    options = {"include-cursor": GLib.Variant("b", with_pointer)}
    question = GLib.Variant("(iiuua{sv}h)", (int(x) - 50, int(y) - 50, 100, 100, options, 0))
    answer, _ = Gio.bus_get_sync(Gio.BusType.SESSION).call_with_unix_fd_list_sync(
        "org.kde.KWin", "/org/kde/KWin/ScreenShot2", "org.kde.KWin.ScreenShot2", "CaptureArea", question, None, 0, 5000,
        Gio.UnixFDList.new_from_array([its]), None)
    with open(ours, "rb") as pipe:
        return pipe.read(answer.unpack()[0]["stride"] * 100)


class Question:
    """A window with a text field on the extra screen of the first laptop. Another window has the keyboard."""

    def __init__(self):
        self._window = subprocess.Popen(["kdialog", "--inputbox", "name"], stdout=subprocess.PIPE,
                                        stderr=subprocess.DEVNULL, text=True)
        time.sleep(2)
        find = """const window = workspace.windowList().find(it => it.resourceClass.includes("kdialog"));
            const screen = workspace.screens.find(it => it.name.endsWith("Laptop1"));"""
        tell_kwin(f"{find} workspace.sendClientToScreen(window, screen);")
        x, y, width, height = json.loads(tell_kwin(f"""{find} print(JSON.stringify(
            [window.x - screen.geometry.x, window.y - screen.geometry.y, window.width, window.height]));"""))

        # The way of the mouse to the text field. It starts anywhere, and goes to the last corner of all screens first.
        # KEEP it away from the corners between two screens. KDE holds every mouse there for 2000 pixels.
        self.way = ((0, -10000), (0, 300), (10000, 0), (0, 10000), (x + width / 2 - 1920, y + height * 0.55 - 1080))

        self._other = subprocess.Popen(["kdialog", "--msgbox", "hello"], stderr=subprocess.DEVNULL)
        time.sleep(1)
        tell_kwin("""workspace.sendClientToScreen(workspace.activeWindow,
                     workspace.screens.find(it => !it.name.includes("Laptop")));""")

    def answer(self, seconds):
        """What was typed, or None when nobody answers in time."""
        wait_until(lambda: self._window.poll() is not None, seconds)
        return self._window.stdout.read().strip() if self._window.poll() is not None else None

    def close(self):
        for window in self._window, self._other:
            window.kill()


def sign_in_again():
    """Does with the app what happens when the user signs out and in again."""
    real_systemctl("stop", f"app-{ID}*")
    for service in glob.glob(f"app-{ID}*", root_dir=f"{UNITS}/graphical-session.target.wants"):
        real_systemctl("start", service)


def crash(*names):
    """Kills programs of the desktop, and starts them again like systemd does."""
    for number, program in enumerate(STARTED):
        if os.path.basename(program.args[0]) in names:
            program.kill()
            program.wait()
            STARTED[number] = _run(program.args)


def stop():
    """Stops everything that would stay after the desktop is gone."""
    for program in STARTED:
        program.terminate()
    real_systemctl("stop", f"app-{ID}*")
    for pattern in (f"{UNITS}/*.wants/app-{ID}*", f"{UNITS}/app-{ID}*"):
        for path in glob.glob(pattern):
            shutil.rmtree(path) if os.path.isdir(path) else os.remove(path)
    real_systemctl("daemon-reload")
    real_systemctl("reset-failed", f"app-{ID}*")


def real_systemctl(*words):
    real = {**os.environ, "XDG_RUNTIME_DIR": RUN, "DBUS_SESSION_BUS_ADDRESS": f"unix:path={RUN}/bus"}
    subprocess.run(["/usr/bin/systemctl", "--user", *words], env=real, capture_output=True, check=False)


def wait_until(ready, seconds=15):
    """Waits until something is true, and returns what ready() gives."""
    end = time.monotonic() + seconds
    while not (answer := ready()) and time.monotonic() < end:
        while GLib.MainContext.default().iteration(False):
            pass
        time.sleep(0.05)
    return answer


def _copy_app():
    """Copies the app and gives the copy its own ID, port and name on the network."""
    folder = os.path.dirname(APP)
    shutil.copytree(REPO, folder, ignore=shutil.ignore_patterns(".git", "build", "dist", "tests", "__pycache__"))
    for path, _, names in os.walk(folder):
        for name in names:
            if name.endswith((".py", ".qml", ".js", ".json")):
                with open(f"{path}/{name}", "r+", encoding="utf-8") as file:
                    text = file.read()
                    text = text.replace(REAL_ID, ID).replace("PORT = 1715", f"PORT = {PORT}")
                    text = text.replace("_second-screen._tcp", f"_check-{PORT}._tcp")
                    file.seek(0)
                    file.write(text)

    # The services run in this desktop, where systemd cannot see their names on the message bus.
    # Our stand-ins are the first ones that the app finds.
    os.makedirs(UNITS, exist_ok=True)
    settings = "[Service]\nType=simple\n" + "".join(f'Environment="{name}={os.environ[name]}"\n' for name in SETTINGS)
    systemctl = SYSTEMCTL
    for gap, word in (("@ID@", ID), ("@RUN@", RUN), ("@UNITS@", UNITS), ("@FOLDER@", FOLDER)):
        systemctl = systemctl.replace(gap, word)
    for name, text in (("systemctl", systemctl), ("systemd-run", SYSTEMD_RUN), ("settings.conf", settings)):
        with open(f"{FOLDER}/{name}", "w", encoding="utf-8") as file:
            file.write(text)
        os.chmod(f"{FOLDER}/{name}", 0o700)


def _pass_on_what_systemd_says(bus):
    """The app listens to systemd on its own bus. The real systemd is on another one, so this passes its news on."""
    node = Gio.DBusNodeInfo.new_for_xml(f'<node><interface name="{SYSTEMD}.Manager"><method name="Subscribe"/>'
                                        "</interface></node>")
    bus.register_object("/org/freedesktop/systemd1", node.interfaces[0], lambda *call: call[-1].return_value(None))
    Gio.bus_own_name_on_connection(bus, SYSTEMD, Gio.BusNameOwnerFlags.NONE, None, None)

    def pass_on(_bus, _sender, path, interface, name, details):
        if FOLDER[-8:].replace("_", "_5f") in path:
            bus.emit_signal(None, path, interface, name, details)

    # KEEP the connection in this list, or Python closes it when this function ends
    flags = Gio.DBusConnectionFlags.AUTHENTICATION_CLIENT | Gio.DBusConnectionFlags.MESSAGE_BUS_CONNECTION
    real = Gio.DBusConnection.new_for_address_sync(f"unix:path={RUN}/bus", flags, None, None)
    REAL_BUS.append(real)
    real.call_sync(SYSTEMD, "/org/freedesktop/systemd1", f"{SYSTEMD}.Manager", "Subscribe", None, None, 0, 20000, None)
    real.signal_subscribe(SYSTEMD, "org.freedesktop.DBus.Properties", "PropertiesChanged", None, f"{SYSTEMD}.Service",
                          Gio.DBusSignalFlags.NONE, pass_on)


def _run(command):
    """Starts a program of the desktop."""
    program = subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    # KEEP this for the programs that come after PipeWire. WirePlumber ends at once when nobody answers there.
    wait_until(_pipewire_answers)
    return program


def _pipewire_answers():
    with socket.socket(socket.AF_UNIX) as line:
        return line.connect_ex(f"{os.environ['XDG_RUNTIME_DIR']}/pipewire-0") == 0


def _program(name):
    """Not every system has these programs in the same folder."""
    folders = "/usr/lib", "/usr/libexec", *glob.glob("/usr/lib/*/libexec")
    return next(path for folder in folders if os.path.exists(path := f"{folder}/{name}"))


def _has_owner(bus, name):
    question = GLib.Variant("(s)", (name,))
    return bus.call_sync("org.freedesktop.DBus", "/", "org.freedesktop.DBus", "NameHasOwner", question, None, 0, 3000,
                         None).unpack()[0]
