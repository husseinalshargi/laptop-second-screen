"""The talk with KDE about the extra screen, with a stand-in for KDE's portal."""
import socket
import unittest
from unittest import mock

from gi.repository import GLib

from laptop_second_screen import dbus
from laptop_second_screen.main_laptop import extra_screen, portal
from laptop_second_screen.main_laptop.extra_screen import ExtraScreen
from laptop_second_screen.main_laptop.portal import PermissionDenied
from laptop_second_screen.status import ASKING

SCREEN = {"streams": [(42, {})], "restore_token": "new permission"}


class Portal:
    """Answers like KDE's portal does: first the call, and later a signal with the result."""

    def __init__(self):
        # How long the user needs, what comes then, and everything that was asked
        self.seconds, self.answer, self.calls = 0, (0, SCREEN), []
        self._listening, self._guards = {}, {}

    def watch(self, _bus, name, _flags, _appeared, vanished):
        self._guards[name] = vanished

    def crash(self):
        """KDE's part of the portal is gone. The other part then says the same as after a click of the user."""
        self._guards["org.freedesktop.impl.portal.desktop.kde"]()
        self.close_screen()

    def get_unique_name(self):
        return ":1.7"

    def signal_subscribe(self, _sender, _interface, signal, path, _argument, _flags, heard):
        self._listening[path, signal] = heard
        return path, signal

    def signal_unsubscribe(self, listening):
        del self._listening[listening]

    def call_sync(self, _service, path, _interface, method, arguments, *_more):
        words = arguments.unpack() if arguments else ()
        self.calls.append(method if method != "Close" else f"Close {path.split('/')[-1][:6]}")
        if method in ("CreateSession", "SelectSources", "Start"):
            path = f"{portal.PATH}/request/1_7/{words[-1]['handle_token']}"
            result = {"CreateSession": (0, {"session_handle": "/session"}), "SelectSources": (0, {})}
            GLib.timeout_add(int(self.seconds * 1000) if method == "Start" else 0, self._say, path,
                             result.get(method, self.answer))
            self.options = words[-1]
        return GLib.Variant("()", ())

    def line_to_pipewire(self):
        self.pipewire, line = socket.socketpair()
        return line

    def close_screen(self):
        self._listening["/session", "Closed"]()

    def _say(self, path, result):
        if heard := self._listening.get((path, "Response")):
            variants = {"session_handle": "s", "streams": "a(ua{sv})", "restore_token": "s"}
            code, facts = result
            heard(None, None, path, None, None, GLib.Variant("(ua{sv})", (
                code, {name: GLib.Variant(variants[name], value) for name, value in facts.items()})))


class ExtraScreenTest(unittest.TestCase):
    def setUp(self):
        self.memory, self.portal, self.link, self.own_was_off = {}, Portal(), mock.Mock(), False
        self.is_gone = mock.Mock(return_value=True)
        laptop = mock.Mock(recall=lambda name: self.memory.get(name, ""), remember=self.memory.__setitem__)
        for patch in (mock.patch.object(portal.Gio, "bus_watch_name_on_connection", self.portal.watch),
                      mock.patch.object(portal.Gio, "bus_unwatch_name"),
                      mock.patch.object(portal, "AT_ONCE", 0.3),
                      mock.patch.multiple(extra_screen.screens, turn_own_on=lambda: self.own_was_off,
                                          is_gone=lambda laptop_id: self.is_gone()),
                      mock.patch.multiple(extra_screen, tell=mock.DEFAULT,
                                          _line_to_pipewire=self.portal.line_to_pipewire)):
            self.mocks = patch.start()
            self.addCleanup(patch.stop)
        self.tell, self.screen = self.mocks["tell"], ExtraScreen(laptop, self.portal)

    def open(self):
        self.screen.open([1920, 1080], self.link)

    def test_kde_knows_us_from_last_time(self):
        self.memory["permission"] = "old permission"
        self.open()
        self.assertEqual(self.screen.node, 42)
        self.assertEqual(self.memory["permission"], "new permission")
        self.assertFalse(self.tell.called)

    def test_the_window_knows_when_kde_asks_the_user(self):
        """Also when there was a permission. The user can take it back, or an upgrade of KDE has thrown it away."""
        for permission in ("", "a permission that KDE does not know anymore"):
            with self.subTest(permission):
                self.tell.reset_mock()
                self.memory["permission"], self.portal.seconds = permission, 0.6
                self.open()
                self.tell.assert_called_once_with(ASKING)
                self.assertTrue(self.screen.is_open())
                self.screen.close()

    def test_it_starts_again_when_kde_has_turned_the_own_screen_off(self):
        """All windows are on the extra screen then. When it goes away, KDE puts them back."""
        self.own_was_off = True
        self.open()
        start = ["CreateSession", "SelectSources", "Start"]
        self.assertEqual(self.portal.calls, [*start, "Close sessio", *start], "but only once")
        self.assertTrue(self.screen.is_open())

    def test_a_new_one_waits_until_the_old_one_is_gone(self):
        """Otherwise KDE gives it another name, and arrange() never finds it."""
        self.open()
        asked = []
        self.is_gone = mock.Mock(side_effect=lambda: asked.append(len(self.portal.calls)) or len(asked) > 2)
        self.screen.open([1280, 720], self.link)
        self.assertEqual(self.portal.calls[asked[-1]:], ["CreateSession", "SelectSources", "Start"])
        self.assertEqual(len(asked), 3)

    def test_a_no_leaves_nothing_behind(self):
        self.portal.answer = 1, {}
        self.assertRaises(PermissionDenied, self.open)
        self.assertFalse(self.screen.is_open())
        self.assertEqual(self.portal.calls[-1], "Close sessio")

    def test_a_kde_that_hangs_is_explained(self):
        self.portal.call_sync = mock.Mock(side_effect=GLib.Error("Timeout was reached"))
        with mock.patch.object(portal, "log") as log:
            self.assertRaisesRegex(RuntimeError, r"KDE did not answer \(CreateSession\)", self.open)
        self.assertIn("Timeout was reached", log.call_args[0][0])

    def test_a_kde_that_cannot_do_it_is_explained(self):
        self.portal.answer = 2, {}
        self.assertRaisesRegex(RuntimeError, r"KDE could not make the extra screen \(Start\)", self.open)

    def test_when_the_second_laptop_leaves_kde_stops_asking(self):
        self.portal.seconds = 60
        self.link.beat.side_effect = ConnectionError("the other laptop is gone")
        with mock.patch.object(dbus.time, "monotonic", mock.Mock(side_effect=range(1000))):
            self.assertRaisesRegex(ConnectionError, "is gone", self.open)
        self.assertEqual(self.portal.calls[-2:], ["Close second", "Close sessio"])

    def test_a_permission_that_comes_too_late_is_still_kept(self):
        """KDE has thrown the old one away already, so without the new one it would ask the user again."""
        self.portal.seconds = 0.5
        self.link.beat.side_effect = ConnectionError("the other laptop is gone")
        self.open()
        self.assertEqual(self.memory["permission"], "new permission")

    def test_the_user_stops_sharing(self):
        self.open()
        self.assertFalse(self.screen.has_ended() or self.screen.has_crashed())
        self.portal.close_screen()
        self.assertTrue(self.screen.has_ended())
        self.assertFalse(self.screen.has_crashed())

    def test_a_crash_is_not_the_user(self):
        """KDE then closes the screen with the same words."""
        def crash_of_pipewire():
            self.portal.pipewire.close()
            self.portal.close_screen()

        for crash in self.portal.crash, crash_of_pipewire:
            with self.subTest(crash.__name__):
                self.open()
                self.assertFalse(self.screen.has_ended() or self.screen.has_crashed())
                crash()
                self.assertTrue(self.screen.has_crashed())
                self.assertFalse(self.screen.has_ended())
                self.screen.close()
                self.assertFalse(self.screen.has_ended() or self.screen.has_crashed())

    def test_the_same_screen_stays_after_a_break(self):
        self.open()
        self.open()
        self.assertEqual(self.portal.calls.count("Start"), 1)

    def test_the_hand_of_the_second_laptop_stays_after_a_break(self):
        """KDE tells the user about every new one."""
        with mock.patch.object(extra_screen, "Hand", side_effect=lambda laptop: mock.Mock()):
            self.open()
            self.assertIsNone(self.screen.hand(False))
            first = self.screen.hand(True)
            self.assertIs(self.screen.hand(True), first)

            # It ends by itself when something is wrong, and the next connection tries it again
            first.works.return_value = False
            second = self.screen.hand(True)
            self.assertIsNot(second, first)
            self.assertIsNone(self.screen.hand(False))
            third = self.screen.hand(True)
            self.screen.close()
        self.assertTrue(first.close.called and second.close.called and third.close.called)


if __name__ == "__main__":
    unittest.main()
