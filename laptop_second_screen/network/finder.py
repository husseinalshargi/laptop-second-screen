"""How the laptops find each other. The second laptop announces itself on the network, and the main laptop looks."""
import hashlib
import ipaddress
import os
import socket
import ssl
import time
from contextlib import suppress
from functools import cache

from gi.repository import Gio, GLib

from .. import STOP, log
from ..dbus import call, handle_events, wait_for
from .link import Link

# KEEP both the same on the two laptops, or they do not find each other.
# KEEP the port between 1714 and 1764. Many KDE systems open these for KDE Connect, which itself starts at 1716.
# With another port, people have to change the firewall of the second laptop.
PORT = 1715
SERVICE = "_second-screen._tcp"

# Avahi is the Linux service that finds devices on the local network
AVAHI = "org.freedesktop.Avahi"

# For Avahi: use every network card, with IPv4 and IPv6
ANY = -1

# Seconds between two announcements on the network
ANNOUNCE_EVERY = 60

# Some universities and providers use these inside. Like private addresses, they never exist on the internet.
SHARED = ipaddress.ip_network("100.64.0.0/10")


def listen():
    """Second laptop: opens the port that the main laptop connects to."""
    if socket.has_dualstack_ipv6():
        return socket.create_server(("", PORT), family=socket.AF_INET6, dualstack_ipv6=True)
    return socket.create_server(("", PORT))


def is_nearby(address, own):
    """True for an address in our own network, false for one on the internet. `own` is the one of this laptop."""
    address, own = (ipaddress.ip_address(text.removeprefix("::ffff:")) for text in (address, own))
    if address.is_private or address.is_link_local or address in SHARED:
        return True

    # Almost every home with IPv6 has addresses inside that also exist on the internet, and some networks with IPv4 too.
    # The ones of the same network begin alike.
    return address in ipaddress.ip_network((own, 64 if own.version == 6 else 24), strict=False)


class Announcement:
    """Second laptop: tells the network that it is here."""

    def __init__(self):
        self._entry, self._next_time = None, 0
        _system_bus().signal_subscribe(AVAHI, f"{AVAHI}.Server", "StateChanged", "/", None,
                                       Gio.DBusSignalFlags.NONE, self._on_change)

    def look_after(self):
        """Announces this laptop when it is time for that. Call this again and again while nobody is connected."""
        handle_events()

        # KEEP repeating this. Other laptops forget the announcement when the network service restarts.
        if time.monotonic() > self._next_time:
            self._next_time = time.monotonic() + ANNOUNCE_EVERY
            self._announce()

    def _on_change(self, *_signal):
        # KEEP this. When the network changes, Avahi often gives this laptop another name, and then the old announcement
        # leads nowhere.
        self._next_time = 0

    def _announce(self):
        bus = _system_bus()
        if self._entry:
            with suppress(GLib.Error):
                call(bus, AVAHI, self._entry, f"{AVAHI}.EntryGroup", "Free")
        try:
            self._entry = call(bus, AVAHI, "/", f"{AVAHI}.Server", "EntryGroupNew")[0]
            service = GLib.Variant("(iiussssqaay)", (ANY, ANY, 0, _unique_name(), SERVICE, "", "", PORT, []))
            call(bus, AVAHI, self._entry, f"{AVAHI}.EntryGroup", "AddService", service)
            call(bus, AVAHI, self._entry, f"{AVAHI}.EntryGroup", "Commit")
        except GLib.Error as error:
            log("could not announce this laptop on the network:", error.message)


def find(laptop, everywhere):
    """Main laptop: a connection to this second laptop, or None."""
    # Most of the time it still has the address from last time
    key, last = laptop.key(), laptop.recall("address")
    link = connect(last, key) if last else None
    if link or not everywhere:
        return link

    # Otherwise ask the whole network. When its name is there, do not bother the other laptops.
    announced = _announced()
    known = [found for found in announced if found[0] == laptop.recall("announced")]
    for name, address in known or announced:
        if address != last and (link := connect(address, key)):
            laptop.remember("announced", name)
            return link
    return None


def connect(address, key):
    """A connection to the second laptop at this address, or None."""
    # KEEP this. Many addresses that do not answer would take longer than systemd waits for the end of the service.
    if STOP.is_set():
        return None
    try:
        sock = socket.create_connection((address, PORT), timeout=1.5)
    except OSError:
        return None

    # Somebody answered. Now see if it has our key.
    try:
        return Link(sock, key, main=True)
    except ssl.SSLError as error:
        log(f"{address} answered, but it has another key ({error.reason})")
    except OSError:
        pass
    sock.close()
    return None


def _unique_name():
    """The name of this laptop, with four letters behind it.

    Many laptops keep the name from the installer. And two users of the same laptop are two different second laptops.
    """
    with open("/etc/machine-id", "rb") as file:
        facts = file.read() + str(os.getuid()).encode()
    letters = hashlib.sha256(b"laptop-second-screen" + facts).hexdigest()[:4]
    return f"{socket.gethostname()[:50]} {letters}"


@cache
def _system_bus():
    """KEEP this connection for as long as the app runs, because the announcement ends with it."""
    return Gio.bus_get_sync(Gio.BusType.SYSTEM)


def _announced():
    """The names and addresses of the second laptops that have announced themselves, IPv4 first."""
    bus = _system_bus()
    found, done, laptops = [], [], []

    def heard(_bus, _sender, _path, _interface, signal, details):
        if signal == "ItemNew":
            found.append(details.unpack()[:5])
        elif signal == "AllForNow":
            done.append(True)

    # KEEP listening before asking, or a fast answer is missed
    listening = bus.signal_subscribe(AVAHI, f"{AVAHI}.ServiceBrowser", None, None, None,
                                     Gio.DBusSignalFlags.NONE, heard)
    try:
        question = GLib.Variant("(iissu)", (ANY, ANY, SERVICE, "", 0))
        browser = call(bus, AVAHI, "/", f"{AVAHI}.Server", "ServiceBrowserNew", question)[0]
        wait_for(lambda: done, seconds=2)
        call(bus, AVAHI, browser, f"{AVAHI}.ServiceBrowser", "Free")
    except GLib.Error as error:
        log("could not search the network:", error.message)
    finally:
        bus.signal_unsubscribe(listening)

    # An old announcement may not answer anymore. The others still count.
    for announcement in found:
        if STOP.is_set():
            return []
        with suppress(GLib.Error, OSError):
            laptops.append((announcement[2], _address_of(bus, announcement)))
    return sorted(set(laptops), key=lambda laptop: ":" in laptop[1])


def _address_of(bus, announcement):
    """Turns one announcement into an address."""
    card, protocol, name, kind, domain = announcement
    question = GLib.Variant("(iisssiu)", (card, protocol, name, kind, domain, protocol, 0))
    address = call(bus, AVAHI, "/", f"{AVAHI}.Server", "ResolveService", question, timeout=1000)[7]

    # A local IPv6 address only works together with the name of its network card
    if ":" in address and ipaddress.ip_address(address).is_link_local:
        address += f"%{socket.if_indextoname(card)}"
    return address
