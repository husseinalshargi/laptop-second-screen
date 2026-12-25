"""The encrypted connection between the two laptops.

KEEP everything on this one connection. The pictures once had their own, and they froze while the
heartbeats on the other one still said that all was well.
"""
import json
import math
import queue
import select
import socket
import ssl
import threading
import time
from contextlib import suppress

from .. import STOP

# Raise this number when the messages or the picture format change.
# Two laptops with different numbers then say so, instead of failing in strange ways.
PROTOCOL = 1

# Seconds between two heartbeats, and how long the other laptop may be silent before it counts as gone
BEAT = 1.0
SILENCE = 5.0

# After a break, both laptops wait this many seconds for each other. The extra screen and the last picture stay
# meanwhile, so a short break in the network only looks like a picture that stands still.
PATIENCE = 20.0

# A picture that breaks within this many seconds never really worked
EARLY = 10.0

# How many pictures may be on the way before the main laptop waits
ON_THE_WAY = 3

# No picture is as big as this. Without a limit, the other laptop could fill the memory of this one.
BIGGEST = 64 * 2 ** 20

# The first byte of a packet says what is inside. The next four bytes are its length.
MESSAGE = 0
PICTURE = 1
RECEIVED = 2
HAND = 3


class Link:
    """A working connection to the other laptop."""

    def __init__(self, sock, key, main):
        # With the name of the network card, because a local IPv6 address does not work without it
        numbers = socket.NI_NUMERICHOST | socket.NI_NUMERICSERV
        self.address = socket.getnameinfo(sock.getpeername(), numbers)[0].removeprefix("::ffff:")

        # Called with every picture that arrives, and with everything that the user of the other laptop does with the
        # mouse and the keyboard. Set them before the other laptop starts to send.
        self.on_picture = lambda data: None
        self.on_hand = lambda event: None

        # For the log: how many pictures went through, and how many seconds the slowest one took
        self.pictures = 0
        self.slowest = 0.0

        # Why the connection has ended, or nothing as long as it works
        self.ended = ""

        # True when the other laptop has said goodbye, so it does not come back in a moment, and what is wrong there
        self.goodbye = False
        self.problem = ""

        # Send small packets at once, and give up on a dead network after a few seconds
        sock.settimeout(SILENCE)
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_USER_TIMEOUT, int(SILENCE * 1000))

        # KEEP this small. It is how much may wait to be sent, so a big number means late pictures.
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NOTSENT_LOWAT, 65536)

        # This raises an OSError when the other side has a different key
        self._sock = _encryption(key, main).wrap_socket(sock, server_side=not main)
        self._sock.setblocking(False)

        # Both threads send and use the socket, but only one may do that at a time
        self._using_socket = threading.Lock()
        self._sending = threading.Lock()

        # How many of our pictures the other laptop has confirmed
        self._received = 0
        self._new_room = threading.Condition()

        self._messages = queue.SimpleQueue()
        self._heard = self._sent = time.monotonic()
        self._reader = threading.Thread(target=self._read, daemon=True)
        self._reader.start()

    def beat(self):
        """Sends a heartbeat when it is time. Raises ConnectionError when the other laptop is gone.

        KEEP calling this from the loop that handles the pictures. If that loop gets stuck, the heartbeats
        stop, the other laptop notices, and both start again. A separate thread would hide the problem.
        """
        now = time.monotonic()
        if self.ended or now - self._heard > SILENCE:
            raise ConnectionError(self.ended or "nothing came from the other laptop anymore")
        if now - self._sent >= BEAT:
            self.send({})

    def has_room(self, seconds):
        """Waits until the other laptop can take another picture.

        KEEP asking this before every picture. Otherwise pictures pile up on a slow network
        or a slow laptop, and the screen gets later and later.
        """
        with self._new_room:
            return self._new_room.wait_for(lambda: self.pictures - self._received < ON_THE_WAY, seconds)

    def send(self, data, kind=MESSAGE, seconds=SILENCE):
        """Sends a message (a dict), a click or a key (a list) or a picture (bytes), or gives up after some seconds."""
        started = time.monotonic()
        body = data if kind in (PICTURE, RECEIVED) else json.dumps(data).encode()
        packet = memoryview(bytes([kind]) + len(body).to_bytes(4) + body)

        # The network may take only a part each time
        with self._sending:
            while packet:
                packet = packet[self._when_ready(self._sock.send, packet, seconds):]

        self._sent = time.monotonic()
        if kind == PICTURE:
            self.pictures += 1
            self.slowest = max(self.slowest, self._sent - started)

    def next_message(self, seconds=math.inf, meanwhile=lambda: None):
        """Waits for the next message, and keeps the connection alive meanwhile."""
        end = time.monotonic() + seconds
        while time.monotonic() < end and not STOP.is_set():
            self.beat()
            meanwhile()
            try:
                return self._messages.get(timeout=0.25)
            except queue.Empty:
                pass
        raise TimeoutError("the other laptop did not answer")

    def leave(self, problem=""):
        """Closes the connection for good. The other laptop does not wait then, and it hears what is wrong here."""
        with suppress(OSError):
            self.send({"goodbye": problem}, seconds=1)

            # The other laptop then closes the connection. Closing it here first could lose what is still on the way.
            self._reader.join(1)
        self.close()

    def close(self, reason="this laptop has closed the connection"):
        # Only the first reason is the true one
        self.ended = self.ended or reason
        with self._using_socket:
            # Tell the other laptop right away, and wake up our own reading thread
            with suppress(OSError):
                self._sock.shutdown(socket.SHUT_RDWR)
            self._sock.close()

    def _read(self):
        """Receives packets for as long as the connection lasts. Runs in its own thread."""
        data, reason = bytearray(), "the other laptop has closed the connection"
        try:
            while chunk := self._when_ready(self._sock.recv, 65536, SILENCE):
                self._heard = time.monotonic()
                data += chunk
                if len(data) > BIGGEST:
                    raise ValueError("the other laptop sent too much at once")

                # Take out every packet that is complete
                while len(data) >= 5 and len(data) >= 5 + (size := int.from_bytes(data[1:5])):
                    kind, body = data[0], bytes(data[5:5 + size])
                    del data[:5 + size]
                    self._handle(kind, body)
        except (OSError, ValueError, TypeError) as error:
            reason = str(error)
        self.close(reason)

    def _handle(self, kind, body):
        if kind == PICTURE:
            self.pictures += 1
            self.on_picture(body)
            self.send(b"", RECEIVED)
        elif kind == RECEIVED:
            with self._new_room:
                self._received += 1
                self._new_room.notify()
        elif kind == HAND:
            # KEEP this here in the reading thread. The other one waits for new pictures, and a click would come late.
            self.on_hand(json.loads(body))
        elif message := dict(json.loads(body)):
            # An empty message is only a heartbeat
            if "goodbye" in message:
                # The window shows it, and a tooltip would take it for a web page with these signs in it
                self.goodbye, self.problem = True, str(message["goodbye"])[:200].translate(str.maketrans("<>", "()"))
                raise ConnectionError(self.problem or "it was turned off on the other laptop")
            self._messages.put(message)

    def _when_ready(self, action, argument, seconds):
        """Does one read or one send, and waits for the network when needed."""
        end = time.monotonic() + seconds
        while True:
            with self._using_socket:
                if self.ended:
                    raise ConnectionError(self.ended)
                try:
                    return action(argument)
                except ssl.SSLWantReadError:
                    wanted = [self._sock], [], []
                except ssl.SSLWantWriteError:
                    wanted = [], [self._sock], []

            # KEEP this wait outside the lock, or reading blocks sending
            if time.monotonic() > end:
                raise TimeoutError("nothing went through the network anymore")
            try:
                select.select(*wanted, 0.5)
            except ValueError:
                # Somebody closed the connection meanwhile
                raise ConnectionError(self.ended) from None


def _encryption(key, main):
    """TLS with a shared key. Only a laptop that knows the key can connect or listen in."""
    tls = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT if main else ssl.PROTOCOL_TLS_SERVER)

    # KEEP both lines the same on both laptops, or they cannot connect.
    # ECDHE keeps old recordings secret, even if someone gets the key later.
    tls.minimum_version = tls.maximum_version = ssl.TLSVersion.TLSv1_2
    tls.set_ciphers("ECDHE-PSK-CHACHA20-POLY1305")

    # There are no certificates to check. The key already proves who the other side is.
    if main:
        tls.check_hostname = False
        tls.verify_mode = ssl.CERT_NONE
        tls.set_psk_client_callback(lambda hint: ("laptop-second-screen", key))
    else:
        tls.set_psk_server_callback(lambda identity: key)
    return tls
