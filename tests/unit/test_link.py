"""The encrypted connection: who gets in, what arrives, and what happens when one side goes quiet or gets stuck."""
import socket
import ssl
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest import mock

from laptop_second_screen.network import link
from laptop_second_screen.network.link import PICTURE, Link

KEY, OTHER_KEY = b"k" * 32, b"x" * 32


class LinkTest(unittest.TestCase):
    def setUp(self):
        self.door = socket.create_server(("127.0.0.1", 0))
        self.addCleanup(self.door.close)

    def connect(self, main_key=KEY, second_key=KEY):
        """Both ends of a connection. An end that was refused is its error instead."""
        def attempt(make):
            try:
                end = make()
                self.addCleanup(end.close)
                return end
            except OSError as error:
                return error

        with ThreadPoolExecutor() as pool:
            second = pool.submit(attempt, lambda: Link(self.door.accept()[0], second_key, main=False))
            main = attempt(lambda: Link(socket.create_connection(self.door.getsockname()), main_key, main=True))
            return main, second.result()

    def quick(self):
        """Makes the waiting times short, but still longer than a busy computer may stall."""
        for name, seconds in (("SILENCE", 1.5), ("BEAT", 0.1)):
            patch = mock.patch.object(link, name, seconds)
            patch.start()
            self.addCleanup(patch.stop)

    def gone_within(self, seconds, end):
        """True when this end notices in time that the other one is gone."""
        limit = time.monotonic() + seconds
        while time.monotonic() < limit:
            try:
                end.beat()
            except ConnectionError:
                return True
            time.sleep(0.02)
        return False

    def test_messages_and_pictures_arrive_unchanged(self):
        main, second = self.connect()
        pictures, all_here = [], threading.Event()
        second.on_picture = lambda data: (pictures.append(data), len(pictures) == 3 and all_here.set())
        sent = [b"", b"small", bytes(range(256)) * 8000]
        for data in sent:
            main.send(data, PICTURE)
        second.send({"protocol": 1, "name": "second"})
        self.assertEqual(main.next_message(2), {"protocol": 1, "name": "second"})
        self.assertTrue(all_here.wait(2))
        self.assertEqual(pictures, sent)
        self.assertEqual((main.pictures, second.pictures), (3, 3))

    def test_wrong_key_is_refused_on_both_sides(self):
        for end in self.connect(main_key=OTHER_KEY):
            self.assertIsInstance(end, ssl.SSLError)

    def test_visitor_without_encryption_is_refused(self):
        with ThreadPoolExecutor() as pool:
            second = pool.submit(lambda: Link(self.door.accept()[0], KEY, main=False))
            with socket.create_connection(self.door.getsockname()) as visitor:
                visitor.sendall(b"GET / HTTP/1.1\r\n\r\n")
                self.assertRaises(ssl.SSLError, second.result, 5)

    def test_heartbeats_keep_a_quiet_connection_alive(self):
        self.quick()
        main, second = self.connect()
        end = time.monotonic() + 2.5
        while time.monotonic() < end:
            main.beat()
            second.beat()
            time.sleep(0.02)

    def test_silence_counts_as_gone(self):
        self.quick()
        main, _second = self.connect()  # the second end never calls beat(), as if its loop were stuck
        self.assertTrue(self.gone_within(3, main))

    def test_a_stuck_picture_is_noticed_on_both_sides(self):
        self.quick()
        main, second = self.connect()
        stuck = threading.Event()
        self.addCleanup(stuck.set)
        second.on_picture = lambda data: stuck.wait()
        with self.assertRaises(OSError):
            for _ in range(200):
                main.send(bytes(200_000), PICTURE)

        # The laptop with the stuck picture notices it too, so both start again
        self.assertTrue(self.gone_within(3, second))

    def test_a_slow_laptop_gets_only_a_few_pictures_at_once(self):
        main, second = self.connect()
        slow = threading.Event()
        self.addCleanup(slow.set)
        second.on_picture = lambda data: slow.wait()
        while main.has_room(0.1) and main.pictures < 50:
            main.send(b"picture", PICTURE)
        self.assertEqual(main.pictures, link.ON_THE_WAY)
        slow.set()
        self.assertTrue(main.has_room(2))

    def test_waiting_for_a_message_ends_with_the_connection(self):
        main, second = self.connect()
        threading.Timer(0.3, main.close).start()
        self.assertRaises(ConnectionError, second.next_message)

    def test_closing_one_side_ends_the_other(self):
        main, second = self.connect()
        second.close()
        self.assertTrue(self.gone_within(1, main))


if __name__ == "__main__":
    unittest.main()
