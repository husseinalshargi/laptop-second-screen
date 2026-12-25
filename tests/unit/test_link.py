"""The encrypted connection: who gets in, what arrives, and what happens when one side goes quiet or gets stuck."""
import contextlib
import socket
import ssl
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest import mock

from laptop_second_screen.network import link
from laptop_second_screen.network.link import HAND, PICTURE, Link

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
        self.assertEqual(main.ended, "the other laptop has closed the connection")
        self.assertFalse(main.goodbye)

    def test_a_goodbye_says_that_the_other_laptop_does_not_come_back(self):
        main, second = self.connect()
        for number in range(2):
            main.send(b"picture %d" % number, PICTURE)
        main.leave()
        self.assertTrue(self.gone_within(1, second))
        self.assertEqual((second.goodbye, second.problem), (True, ""))

    def test_a_goodbye_can_say_what_is_wrong(self):
        main, second = self.connect()
        second.leave("the decoder is broken")
        self.assertTrue(self.gone_within(1, main))
        self.assertEqual((main.goodbye, main.problem, main.ended), (True, *["the decoder is broken"] * 2))

    def test_nobody_can_fill_the_memory(self):
        main, second = self.connect()
        with mock.patch.object(link, "BIGGEST", 100_000):
            with contextlib.suppress(OSError):
                second.send(bytes(3_000_000), PICTURE)
            self.assertTrue(self.gone_within(2, main))
        self.assertIn("too much", main.ended)

    def test_a_problem_cannot_bring_a_web_page_with_it(self):
        main, second = self.connect()
        second.leave("<img src='https://example.com/picture'>")
        self.assertTrue(self.gone_within(1, main))
        self.assertNotIn("<", main.problem)

    def test_a_strange_message_ends_the_connection(self):
        for strange in (b"[1]", b"7", b'"goodbye"', b"{"):
            main, second = self.connect()
            with mock.patch.object(link.json, "dumps", return_value=mock.Mock(encode=lambda strange=strange: strange)):
                second.send({"strange": True})
            with self.subTest(strange):
                self.assertTrue(self.gone_within(1, main))

    def test_a_click_does_not_wait_for_the_loop_with_the_pictures(self):
        main, second = self.connect()
        clicked = threading.Event()
        main.on_hand = lambda event: clicked.set() if event == ["button", 272, True] else None
        second.send(("button", 272, True), HAND)
        self.assertTrue(clicked.wait(1))
        self.assertTrue(main._messages.empty())

    def test_a_strange_click_ends_the_connection(self):
        main, second = self.connect()
        main.on_hand = mock.Mock(side_effect=ValueError("no mouse does that"))
        second.send(["button", "a lot"], HAND)
        self.assertTrue(self.gone_within(1, main))

    def test_nobody_listens_to_clicks_without_the_switch(self):
        main, second = self.connect()
        second.send(["button", 272, True], HAND)
        second.send({"still": "here"})
        self.assertEqual(main.next_message(1), {"still": "here"})

    def test_a_goodbye_over_a_dead_network_does_not_take_long(self):
        main, second = self.connect()
        stuck = threading.Event()
        self.addCleanup(stuck.set)
        second.on_picture = lambda data: stuck.wait()
        with contextlib.suppress(OSError):
            while True:
                main.send(bytes(200_000), PICTURE, seconds=0.5)
        started = time.monotonic()
        main.leave()
        self.assertLess(time.monotonic() - started, 2)

    def test_a_local_address_keeps_the_name_of_its_network_card(self):
        """Without it, nobody can connect to such an address again."""
        for peer, name in ((("fe80::5", 1715, 0, 1), "fe80::5%lo"), (("192.168.1.5", 1715), "192.168.1.5"),
                           (("::ffff:192.168.1.5", 1715, 0, 0), "192.168.1.5")):
            sock = mock.Mock(getpeername=lambda peer=peer: peer)
            with mock.patch.object(link, "_encryption"), mock.patch.object(link.threading, "Thread"):
                self.assertEqual(Link(sock, KEY, main=True).address, name)


if __name__ == "__main__":
    unittest.main()
