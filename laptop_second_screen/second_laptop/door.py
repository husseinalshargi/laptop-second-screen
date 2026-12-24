"""The second laptop's door. It lets the main laptop in, and a stranger cannot block it."""
import queue
import ssl
import threading

from .. import STOP, log
from ..network.finder import is_nearby, listen
from ..network.link import Link
from ..status import OTHER_CODE, WAITING, tell

# How many visitors may be at the door at the same time
MOST_VISITORS = 20


class Door:
    def __init__(self, laptop):
        self._key = laptop.key()
        self._met = bool(laptop.settings()["name"])
        self._guests = queue.SimpleQueue()
        self._places = threading.Semaphore(MOST_VISITORS)
        self._socket = listen()
        threading.Thread(target=self._open, daemon=True).start()

    def next_guest(self, seconds):
        """The next connection from the main laptop, or None."""
        try:
            return self._guests.get(timeout=seconds)
        except queue.Empty:
            return None

    def _open(self):
        """Every visitor gets an own thread, because a stranger may say nothing for seconds."""
        while True:
            try:
                sock, (address, *_) = self._socket.accept()
            except OSError as error:
                # Try again, because without this thread nobody comes in anymore
                log("could not open the door:", error)
                STOP.wait(1)
                continue

            # KEEP this check, or people on the internet can try keys when the firewall is open
            if not is_nearby(address, sock.getsockname()[0]):
                log(f"refused {address}, because it is not on the local network")
                sock.close()
            elif self._places.acquire(blocking=False):
                threading.Thread(target=self._check, args=(sock, address), daemon=True).start()
            else:
                sock.close()

    def _check(self, sock, address):
        """Only a laptop with our key comes in."""
        try:
            self._guests.put(Link(sock, self._key, main=False))
            self._met = True
        except OSError as error:
            log(f"refused {address}: {error}")
            sock.close()

            # Right after typing the code, this most likely means that it has a mistake. Later it is only another
            # laptop that knocks at every door, because it cannot find its own second laptop.
            if isinstance(error, ssl.SSLError) and not self._met:
                tell(WAITING, OTHER_CODE)
        finally:
            self._places.release()
