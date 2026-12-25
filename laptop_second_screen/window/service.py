"""Works for the window. The window asks over D-Bus, and this does it and says what is going on."""
import json
import signal
import threading

from gi.repository import Gio, GLib

from .. import APP_ID, log
from ..dbus import call, notify, session_bus
from .desk import Desk

# KEEP all arguments texts. The older versions of KDE that we support have no reliable way to send numbers.
INTERFACE = f"""<node><interface name="{APP_ID}">
  <method name="Next"><arg name="seen" type="s" direction="in"/><arg name="desk" type="s" direction="out"/></method>
  <method name="Add"/>
  <method name="Cancel"/>
  <method name="Join"><arg name="code" type="s" direction="in"/><arg name="problem" type="s" direction="out"/></method>
  <method name="Turn"><arg name="number" type="s" direction="in"/><arg name="on" type="s" direction="in"/></method>
  <method name="Move"><arg name="number" type="s" direction="in"/><arg name="side" type="s" direction="in"/></method>
  <method name="Remove"><arg name="number" type="s" direction="in"/></method>
  <method name="Autostart"><arg name="on" type="s" direction="in"/></method>
  <method name="Quality"><arg name="mbit" type="s" direction="in"/></method>
  <method name="Control"><arg name="on" type="s" direction="in"/></method>
  <method name="Arrange"/>
</interface></node>"""

SYSTEMD = "org.freedesktop.systemd1"

# KEEP this below 25 seconds. After that, the window gives up waiting for an answer.
LONGEST_WAIT = 20


def run():
    """Runs until the service is stopped."""
    bus, loop = session_bus(), GLib.MainLoop()
    service = Service(bus)
    bus.register_object("/", Gio.DBusNodeInfo.new_for_xml(INTERFACE).interfaces[0], service.on_call, None, None)
    Gio.bus_own_name_on_connection(bus, APP_ID, Gio.BusNameOwnerFlags.NONE, None, lambda *_: loop.quit())
    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGTERM, loop.quit)
    log("ready for the window")
    loop.run()


class Service:
    def __init__(self, bus):
        self._desk = Desk()
        self._text = ""

        # Windows that wait for something new, with what they have seen already
        self._waiting = []

        # Only one thread at a time may move the screens
        self._arranging = threading.Lock()

        # systemd says when the service of a laptop starts, stops or does something else
        call(bus, SYSTEMD, "/org/freedesktop/systemd1", f"{SYSTEMD}.Manager", "Subscribe")
        bus.signal_subscribe(SYSTEMD, "org.freedesktop.DBus.Properties", "PropertiesChanged", None,
                             f"{SYSTEMD}.Service", Gio.DBusSignalFlags.NONE, self._on_systemd)
        self._look()

    def on_call(self, _bus, _sender, _path, _interface, method, arguments, invocation):
        """The window wants something."""
        arguments = arguments.unpack()
        if method == "Next":
            self._answer_when_new(arguments[0], invocation)
            return
        if method == "Arrange":
            self._arrange()
            invocation.return_value(None)
            return
        try:
            answer = getattr(self._desk, method.lower())(*arguments)
            invocation.return_value(GLib.Variant("(s)", (answer,)) if method == "Join" else None)
        except Exception as problem:  # KEEP this so wide. Without an answer, the window would wait for ever.
            log(f"{method} did not work: {problem!r}")
            invocation.return_dbus_error(f"{APP_ID}.Problem", str(problem))
            notify("That did not work", str(problem))
        self._look()

    def _answer_when_new(self, seen, invocation):
        """Answers at once when the window has not seen the newest state, and otherwise when something changes."""
        if seen != self._text:
            invocation.return_value(GLib.Variant("(s)", (self._text,)))
            return
        self._waiting.append(invocation)
        GLib.timeout_add_seconds(LONGEST_WAIT, self._on_waited, invocation)

    def _on_waited(self, invocation):
        # Nobody tells the app when the user changes the keys in KDE, so look at everything again
        self._look()
        self._answer([invocation])
        return GLib.SOURCE_REMOVE

    def _on_systemd(self, _bus, _sender, path, *_details):
        # The path has the name of the service in it, with other signs instead of the dots
        if "LaptopSecondScreen" in path:
            self._look()

    def _look(self):
        """Looks at all laptops, and tells the windows when something is new."""
        text = json.dumps(self._desk.look())
        if text != self._text:
            self._text = text
            self._answer(self._waiting[:])
            self._arrange()

    def _arrange(self):
        """Puts the extra screens on their sides. This takes some seconds, so it must not hold up the window."""
        def arrange():
            with self._arranging:
                self._desk.arrange()
        threading.Thread(target=arrange, daemon=True).start()

    def _answer(self, invocations):
        for invocation in invocations:
            if invocation in self._waiting:
                self._waiting.remove(invocation)
                invocation.return_value(GLib.Variant("(s)", (self._text,)))
