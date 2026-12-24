"""Who gets in on the second laptop, and that nobody can block the door."""
import socket
import time
import unittest
from unittest import mock

from laptop_second_screen.network.link import Link
from laptop_second_screen.second_laptop import door
from laptop_second_screen.status import OTHER_CODE, WAITING

KEY = b"k" * 32


def main_laptop(name="study"):
    return mock.Mock(key=lambda: KEY, settings=lambda: {"name": name})


class DoorTest(unittest.TestCase):
    def setUp(self):
        self.socket = socket.create_server(("127.0.0.1", 0))
        self.addCleanup(self.socket.close)
        for patch in (mock.patch.object(door, "listen", lambda: self.socket), mock.patch.object(door, "log")):
            patch.start()
            self.addCleanup(patch.stop)

        # Let the visitors' threads finish before the real log comes back
        self.addCleanup(time.sleep, 0.1)

    def visit(self, key=None):
        """Knocks at the door. Without a key, the visitor stays silent."""
        sock = socket.create_connection(self.socket.getsockname())
        self.addCleanup(sock.close)
        if key:
            guest = Link(sock, key, main=True)
            self.addCleanup(guest.close)
        return sock

    def test_silent_strangers_do_not_keep_the_main_laptop_out(self):
        second = door.Door(main_laptop())
        for _ in range(5):
            self.visit()
        started = time.monotonic()
        self.visit(KEY)
        self.assertIsInstance(second.next_guest(2), Link)
        self.assertLess(time.monotonic() - started, 1)

    def visit_with_a_wrong_key(self, name):
        """Returns what the window hears about it."""
        with mock.patch.object(door, "tell") as tell:
            second = door.Door(main_laptop(name))
            self.assertRaises(OSError, self.visit, b"x" * 32)
            self.assertIsNone(second.next_guest(0.3))
        return tell.mock_calls

    def test_a_wrong_key_is_not_a_guest(self):
        self.assertEqual(self.visit_with_a_wrong_key("study"), [])

    def test_a_mistyped_code_is_told(self):
        self.assertEqual(self.visit_with_a_wrong_key(""), [mock.call(WAITING, OTHER_CODE)])

    def test_after_the_right_key_a_wrong_one_does_not_matter(self):
        """KDE may still ask the user of the main laptop, and meanwhile another main laptop tries its own key."""
        with mock.patch.object(door, "tell") as tell:
            second = door.Door(main_laptop(""))
            self.visit(KEY)
            self.assertIsNotNone(second.next_guest(2))
            self.assertRaises(OSError, self.visit, b"x" * 32)
            time.sleep(0.2)
        self.assertFalse(tell.called)

    def test_the_door_survives_a_network_error(self):
        accept, errors = self.socket.accept, [OSError("too many open files")]

        def accept_or_fail():
            if errors:
                raise errors.pop()
            return accept()

        self.socket = mock.Mock(accept=accept_or_fail, getsockname=self.socket.getsockname, close=self.socket.close)
        with mock.patch.object(door.STOP, "wait"):
            second = door.Door(main_laptop())
            self.visit(KEY)
            self.assertIsInstance(second.next_guest(2), Link)

    def test_nobody_from_the_internet(self):
        with mock.patch.object(door, "is_nearby", lambda address, own: False):
            second = door.Door(main_laptop())
            self.assertRaises(OSError, self.visit, KEY)
            self.assertIsNone(second.next_guest(0.3))


if __name__ == "__main__":
    unittest.main()
