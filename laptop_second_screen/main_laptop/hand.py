"""Clicks and types on the main laptop for the user of the second one, like with one more mouse and keyboard.

KDE has to allow this on its own.
"""
import queue
import threading

from gi.repository import Gio, GLib

from .. import log
from ..dbus import handle_events, session_bus, wait_for
from .libei import Devices
from .portal import PATH, PORTAL, UNTIL_TAKEN_BACK, PermissionDenied, Session

# The portal wants numbers for these choices
KEYBOARD, MOUSE = 1, 2

# Nobody moves or turns anything further than this, also not while the network hangs for some seconds
MOST = 10 ** 6


def _way(value):
    return type(value) in (int, float) and -MOST <= value <= MOST


def _one_of(numbers):
    return lambda value: type(value) is int and value in numbers


def _yes_or_no(value):
    return type(value) is bool


# All numbers that Linux has for buttons and for keys. KEEP the strange ones. Fn has one of them on some laptops, and
# something that is not possible ends the connection.
BUTTONS = range(0x100, 0x160)
KEYS = {*range(1, 0x100), *range(0x160, 0x300)}

# What the second laptop may send, and what each value has to be. Ways are to the right and down, in pixels of the
# extra screen. A step of the wheel counts 120.
POSSIBLE = {
    "move": (_way, _way),
    "scroll": (_way, _way),
    "wheel": (_one_of(range(-MOST, MOST)), _one_of(range(-MOST, MOST))),
    "button": (_one_of(BUTTONS), _yes_or_no),
    "key": (_one_of(KEYS), _yes_or_no),
    "still there": (),
}

# With a key down, the second laptop may be silent for this many seconds. After about the same time, KDE types a key
# again.
SILENCE = 0.6

# KDE never repeats these: Ctrl, Shift and Alt on both sides, and the buttons of the mouse
QUIET = {*(("key", code) for code in (29, 97, 42, 54, 56, 100)), *(("button", code) for code in BUTTONS)}


class Hand:
    """The hand of the second laptop. It has a thread of its own, so KDE's question never holds up the pictures."""

    def __init__(self, laptop):
        self._laptop = laptop
        self._events = queue.SimpleQueue()
        self._closing = False
        self._pressed = set()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def works(self):
        return self._thread.is_alive()

    def do(self, event):
        """Takes what the second laptop sends. Raises ValueError when that is not possible."""
        what, *values = event
        checks = POSSIBLE.get(what)

        # KEEP this. The other laptop sends it, and it goes straight into KDE.
        if checks is None or len(checks) != len(values) or not all(
                right(value) for right, value in zip(checks, values, strict=True)):
            raise ValueError("the other laptop sent something that no mouse and no keyboard does")
        self._events.put((what, *values))

    def let_go(self):
        """The connection is gone. Nothing may stay pressed, or the main laptop would go on typing."""
        self._events.put(("let go", set()))

    def close(self):
        self._closing = True
        self.let_go()
        self._thread.join(5)

    def _run(self):
        # KDE's answers have to arrive in this thread
        GLib.MainContext.new().push_thread_default()
        session = devices = None
        try:
            devices = Devices()
            session = Session(session_bus(), "RemoteDesktop", "let it click", self._beat)
            devices.connect(ask_kde(session, self._laptop))
            log("the second laptop can click and type here")

            # KEEP this. KDE's question was maybe open for minutes, and nobody wants the clicks from that time now.
            self._events = queue.SimpleQueue()
            self._work(session, devices)
        except PermissionDenied:
            log("the second laptop may not click here anymore, because the user said so in KDE")
            from ..setup import services
            services.let_others_click(False)
        except (GLib.Error, RuntimeError, OSError) as error:
            if not self._closing:
                log("the second laptop cannot click here:", getattr(error, "message", error))
        finally:
            # KEEP both. With the end of the session, KDE lets go of everything, also when libei was too slow for that.
            if devices:
                devices.close()
            if session:
                session.close()

    def _work(self, session, devices):
        """Does what the second laptop sends, until close(), or until the user ends it in KDE."""
        while not self._closing:
            try:
                event = self._events.get(timeout=SILENCE)
            except queue.Empty:
                # KEEP this. When the network hangs while a key is down, KDE would type it again and again.
                event = "let go", QUIET
            handle_events()
            _check(session)
            try:
                devices.look()
            except RuntimeError:
                # The line can break a moment before KDE says why
                wait_for(lambda: session.ended or session.crashed, 1)
                _check(session)
                raise
            self._act(devices, *event)
        self._act(devices, "let go", set())

    def _act(self, devices, what, *values):
        if what == "let go":
            # Everything but this
            for kind, code in self._pressed - values[0]:
                self._act(devices, kind, code, False)
        elif what != "still there":
            getattr(devices, what)(*values)
            if what in ("button", "key"):
                code, down = values
                (self._pressed.add if down else self._pressed.discard)((what, code))

    def _beat(self):
        """KDE's question may be open while this ends."""
        if self._closing:
            raise ConnectionAbortedError


def _check(session):
    """Raises an error when it is over."""
    # KEEP this order. After a crash, KDE says the same as after a click of the user.
    if session.crashed:
        raise RuntimeError("a part of KDE has crashed")
    if session.ended:
        raise PermissionDenied


def ask_kde(session, laptop):
    """Asks KDE for the mouse and the keyboard, and returns an open line to them."""
    wanted = {"types": GLib.Variant("u", KEYBOARD | MOUSE), "persist_mode": GLib.Variant("u", UNTIL_TAKEN_BACK)}
    if permission := laptop.recall("permission-to-click"):
        wanted["restore_token"] = permission
    session.ask("SelectDevices", "(oa{sv})", session.path, **wanted)

    # The first time, KDE shows its question here
    answer = session.ask("Start", "(osa{sv})", session.path, "", when_open=lambda: None)
    laptop.remember("permission-to-click", answer.get("restore_token", ""))
    reply, files = session_bus().call_with_unix_fd_list_sync(
        PORTAL, PATH, "org.freedesktop.portal.RemoteDesktop", "ConnectToEIS",
        GLib.Variant("(oa{sv})", (session.path, {})), GLib.VariantType("(h)"), Gio.DBusCallFlags.NONE, 5000, None,
        None)
    return files.get(reply.unpack()[0])
