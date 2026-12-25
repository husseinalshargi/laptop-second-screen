"""What the second laptop may do with the mouse and the keyboard of the main one, with a stand-in for KDE."""
import itertools
import unittest
from unittest import mock

from laptop_second_screen.main_laptop import hand
from laptop_second_screen.main_laptop.hand import Hand
from laptop_second_screen.main_laptop.portal import PermissionDenied
from laptop_second_screen.setup import services

LEFT, SHIFT, LETTER = 0x110, 42, 30


class Devices:
    """Writes down what happens."""

    def __init__(self, hand):
        self.done, self._hand = [], hand

    def look(self):
        # The test ends when everything is done
        self._hand._closing = self._hand._events.empty()

    def __getattr__(self, what):
        return lambda *values: self.done.append((what, *values))


class HandTest(unittest.TestCase):
    def setUp(self):
        self.allowed = True
        for patch in (mock.patch.object(hand.threading, "Thread"), mock.patch.object(hand, "log"),
                      mock.patch.object(hand, "handle_events"), mock.patch.object(hand.GLib, "MainContext"),
                      mock.patch.object(services, "let_others_click",
                                        lambda allowed: setattr(self, "allowed", allowed))):
            patch.start()
            self.addCleanup(patch.stop)
        self.hand = Hand(mock.Mock())
        self.devices = Devices(self.hand)

    def work(self, *events, session=None):
        for event in events:
            self.hand.do(event)
        self.hand._closing = False
        self.hand._work(session or mock.Mock(ended=False, crashed=False), self.devices)
        return self.devices.done

    def test_it_does_what_the_mouse_and_the_keyboard_do(self):
        events = [["move", -2.5, 1000], ["button", LEFT, True], ["button", LEFT, False], ["key", LETTER, True],
                  ["key", LETTER, False], ["scroll", 0, -12.5], ["wheel", 0, 120]]
        self.assertEqual(self.work(*events), [tuple(event) for event in events])

    def test_nothing_stays_pressed_when_the_connection_is_gone(self):
        for event in (["key", SHIFT, True], ["key", LETTER, True], ["key", LETTER, False], ["button", LEFT, True]):
            self.hand.do(event)
        self.hand.let_go()
        done = self.work()
        self.assertEqual(sorted(done[4:]), [("button", LEFT, False), ("key", SHIFT, False)])

    def test_a_key_does_not_type_itself_while_the_network_hangs(self):
        """Only what KDE repeats has to go. What the user drags does not fall down, and Shift still counts."""
        looks, meanwhile = itertools.count(1), []

        def look():
            # Four events, then silence, and then the end
            if next(looks) == 6:
                self.hand._closing = True
                meanwhile.extend(self.devices.done[3:])

        self.devices.look = look
        with mock.patch.object(hand, "SILENCE", 0.01):
            done = self.work(["button", LEFT, True], ["key", SHIFT, True], ["key", LETTER, True], ["still there"])
        self.assertEqual(meanwhile, [("key", LETTER, False)])
        self.assertEqual(sorted(done[4:]), [("button", LEFT, False), ("key", SHIFT, False)])

    def test_every_button_and_every_key_gets_in(self):
        """Fn on some laptops has a very high number, and a mouse can have many buttons."""
        for code in 1, 255, 0x16c, 0x1d0, 0x27a, 0x2ff:
            self.hand.do(["key", code, True])
        for code in 0x100, 0x110, 0x118, 0x15f:
            self.hand.do(["button", code, True])

    def test_clicks_from_before_the_yes_are_forgotten(self):
        """KDE's question can be open for minutes, and the user of the second laptop may try to click meanwhile."""
        def ask_kde(_session, _laptop):
            self.hand.do(["button", LEFT, True])
            self.devices.connect = lambda line: self.devices.done.clear()

        with mock.patch.multiple(hand, Session=mock.Mock(return_value=mock.Mock(ended=False, crashed=False)),
                                 session_bus=mock.DEFAULT, Devices=lambda: self.devices, ask_kde=ask_kde):
            self.hand._run()
        self.assertNotIn(("button", LEFT, True), self.devices.done)

    def test_only_a_mouse_and_a_keyboard_get_in(self):
        for event in ([], ["let go", "key"], ["still there", 1], ["close"], ["_do", "ei_unref"], ["move", 0.5],
                      ["move", 0.5, 1e9], ["move", float("nan"), 0], ["move", "0.5", 0], ["move", True, 0],
                      ["button", 1, True], ["button", LEFT, 1], ["button", float(LEFT), True], ["key", 0, True],
                      ["key", LEFT, True], ["key", 0x300, True], ["key", LETTER, None], ["scroll", 1e9, 0],
                      ["wheel", 0, 1e9], ["wheel", 0, 0.5], [["move"], 0, 0], 7, None, {}):
            with self.subTest(event):
                self.assertRaises((ValueError, TypeError), self.hand.do, event)
        self.assertTrue(self.hand._events.empty())

    def test_when_the_user_ends_it_in_kde_the_switch_goes_off(self):
        self.assertRaises(PermissionDenied, self.work, ["move", 1, 1], session=mock.Mock(ended=True, crashed=False))
        with mock.patch.object(hand, "Session", side_effect=PermissionDenied), mock.patch.object(hand, "session_bus"):
            self.hand._run()
        self.assertFalse(self.allowed)

    def test_kde_can_be_slow_to_say_why_it_is_over(self):
        self.devices.look = mock.Mock(side_effect=RuntimeError("KDE has closed the line to libei"))
        for facts, error in (({"ended": True}, PermissionDenied), ({"ended": True, "crashed": True}, RuntimeError),
                             ({}, RuntimeError)):
            session = mock.Mock(ended=False, crashed=False)
            says = mock.Mock(side_effect=lambda *_, session=session, facts=facts: session.configure_mock(**facts))
            with self.subTest(facts), mock.patch.object(hand, "wait_for", says):
                self.assertRaises(error, self.work, ["move", 1, 1], session=session)

    def test_a_problem_is_not_a_no(self):
        """KDE says the same after a crash of its own as after a click of the user."""
        self.assertRaises(RuntimeError, self.work, ["move", 1, 1], session=mock.Mock(ended=True, crashed=True))
        with mock.patch.object(hand, "Session", side_effect=RuntimeError("KDE did not answer")), \
             mock.patch.object(hand, "session_bus"):
            self.hand._run()
        self.assertTrue(self.allowed)


if __name__ == "__main__":
    unittest.main()
