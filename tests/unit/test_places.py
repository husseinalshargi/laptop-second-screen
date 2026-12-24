"""Where the extra screen goes, and which addresses count as nearby."""
import json
import unittest
from unittest import mock

from laptop_second_screen import dbus
from laptop_second_screen.kde import screens
from laptop_second_screen.laptops import Laptop
from laptop_second_screen.network.finder import is_nearby

# KDE calls the extra screens like this
FIRST, SECOND, THIRD = (f"Virtual-virtual-xdp-kde-{Laptop(number).id}" for number in (1, 2, 3))


def screen(number, name, x, width=1920, **more):
    return {"id": number, "name": name, "pos": {"x": x, "y": 0}, "size": {"width": width, "height": 1080}, **more}


class Desktop:
    """A stand-in for KDE. It has screens, and it moves them when somebody tells it to."""

    def __init__(self, *now):
        self.now, self.orders = list(now), []

    def __call__(self, *orders):
        for order in orders if orders != ("-j",) else ():
            _, number, what, value = order.split(".")
            moved = next(screen for screen in self.now if screen["id"] == int(number))
            if what == "position":
                x, y = map(int, value.split(","))
                moved["pos"] = {"x": x, "y": y}
            else:
                moved["priority"] = int(value)
            self.orders.append(order)
        return json.dumps({"outputs": self.now})

    def places(self):
        return {screen["id"]: (screen["pos"]["x"], screen["pos"]["y"]) for screen in self.now}

    def in_line(self):
        return [screen["id"] for screen in sorted(self.now, key=lambda screen: screen["priority"])]


class PlaceTest(unittest.TestCase):
    def setUp(self):
        self.memory = {}
        patch = mock.patch.multiple(screens, log=lambda *words: None, time=mock.Mock(),
                                    remember=self.memory.__setitem__, recall=lambda name: self.memory.get(name, ""))
        patch.start()
        self.addCleanup(patch.stop)

    def arrange(self, desktop, *sides):
        """Puts the first laptop on the first side, and so on. Returns true when something was moved."""
        before = len(desktop.orders)
        with mock.patch.object(screens, "_kscreen", desktop):
            self.done = screens.arrange({Laptop(number).id: side for number, side in enumerate(sides, 1)})
        return len(desktop.orders) > before

    def test_left_of_one_screen(self):
        desktop = Desktop(screen(1, "eDP-1", 0, priority=1), screen(2, FIRST, 1920))
        self.arrange(desktop, "left")
        self.assertEqual(desktop.places(), {2: (0, 0), 1: (1920, 0)})
        self.assertEqual(desktop.in_line(), [1, 2])

    def test_right_of_two_screens(self):
        desktop = Desktop(screen(3, "HDMI-1", 1920, 2560, priority=1), screen(1, "eDP-1", 0, priority=2),
                          screen(2, FIRST, 0))
        self.arrange(desktop, "right")
        self.assertEqual(desktop.places(), {1: (0, 0), 3: (1920, 0), 2: (4480, 0)})
        self.assertEqual(desktop.in_line(), [3, 1, 2])

    def test_the_first_laptop_on_a_side_is_the_nearest(self):
        desktop = Desktop(screen(1, "eDP-1", 0, priority=1), screen(2, FIRST, 1920, 1280), screen(3, SECOND, 3840),
                          screen(4, THIRD, 5760))
        self.arrange(desktop, "left", "left", "right")
        self.assertEqual(desktop.places(), {3: (0, 0), 2: (1920, 0), 1: (3200, 0), 4: (5120, 0)})
        self.assertEqual(desktop.in_line(), [1, 2, 3, 4])

    def test_kde_remembers_the_rest(self):
        """Moving them every time would undo what the user has changed in the display settings."""
        both = screen(1, "eDP-1", 0, priority=1), screen(2, FIRST, 1920), screen(3, SECOND, 3840)
        self.assertTrue(self.arrange(Desktop(*both), "left", "right"))
        self.assertFalse(self.arrange(Desktop(*both), "left", "right"))

        # One laptop goes, and KDE has never seen the other two screens together
        self.assertTrue(self.arrange(Desktop(*both[:2]), "left"))
        self.assertFalse(self.arrange(Desktop(*both), "left", "right"))

        # Both change their sides, and that looks the same when nobody asks who is who
        self.assertTrue(self.arrange(Desktop(*both), "right", "left"))

        # A new side, and a second laptop with another screen
        self.assertTrue(self.arrange(Desktop(*both), "right", "right"))
        self.assertTrue(self.arrange(Desktop(*both[:2], screen(3, SECOND, 3840, 1280)), "right", "right"))

    def test_kde_needs_a_moment_to_add_or_remove_a_screen(self):
        both = screen(1, "eDP-1", 0, priority=1), screen(2, FIRST, 1920), screen(3, SECOND, 3840)
        for now, sides in ((both, ["left"]), (both[:2], ["left", "left"]), ([], ["left"])):
            self.assertFalse(self.arrange(Desktop(*now), *sides))
            self.assertFalse(self.done)
        self.arrange(Desktop(*both), "left", "left")
        self.assertTrue(self.done)

    def test_when_kde_refuses_the_next_time_tries_again(self):
        stubborn = mock.Mock(return_value=json.dumps({"outputs": [screen(1, "eDP-1", 0), screen(2, FIRST, 1920)]}))
        with mock.patch.object(screens, "_kscreen", stubborn):
            screens.arrange({Laptop(1).id: "left"})
        self.assertEqual(self.memory, {})

    def test_with_a_wide_screen_above_the_mouse_can_still_cross_over(self):
        above = {**screen(3, "HDMI-1", 0, 3440, priority=1), "pos": {"x": 0, "y": 0}}
        below = {**screen(1, "eDP-1", 700, priority=2), "pos": {"x": 700, "y": 1440}}
        desktop = Desktop(above, below, screen(2, FIRST, 0))
        self.arrange(desktop, "right")
        self.assertEqual(desktop.places()[2], (3440, 0))

    def test_scaled_screens_count_with_the_size_that_kde_uses(self):
        desktop = Desktop(screen(1, "eDP-1", 0, 2880, scale=1.5, priority=1), screen(2, FIRST, 0))
        self.arrange(desktop, "right")
        self.assertEqual(desktop.places()[2], (1920, 0))

    def test_only_a_real_size_gets_into_the_video_steps(self):
        evil = "1920 ! filesrc location=/etc/hostname"
        for size in (None, "1920x1080", [], [1920], [1920, 1080, 1], [evil, 1080], [1920, evil], [1920.5, 1080],
                     [True, 1080], [0, 1080], [-1920, 1080], [1920, 99999], {"0": 1920, "1": 1080}):
            for version in ((6, 7), (6, 8)):
                with self.subTest(size), mock.patch.object(screens, "kde_version", lambda version=version: version):
                    self.assertRaises(RuntimeError, screens.possible_size, size)

    def test_a_kde_that_tells_its_version_in_another_way_is_a_new_one(self):
        for text, version in (("KWin version: 6.8.4\nQt", (6, 8)), ("KWin 7", (99, 0))):
            with mock.patch.multiple(dbus, session_bus=lambda: None, call=lambda *_, text=text: [text]):
                self.assertEqual(dbus.kde_version(), version)

    def test_the_size_before_kde_6_8_is_always_the_same(self):
        for version, size in (((6, 7), [1920, 1080]), ((6, 8), [2880, 1800])):
            with mock.patch.object(screens, "kde_version", lambda version=version: version):
                self.assertEqual(screens.possible_size([2880, 1800]), size)


class NearbyTest(unittest.TestCase):
    def test_home_and_office_addresses(self):
        for address in ("192.168.1.20", "10.0.0.5", "172.16.4.1", "::ffff:192.168.1.20", "fe80::1", "fd00::5"):
            self.assertTrue(is_nearby(address), address)

    def test_addresses_on_the_internet(self):
        for address in ("8.8.8.8", "::ffff:8.8.8.8", "2001:4860:4860::8888", "100.64.0.1"):
            self.assertFalse(is_nearby(address), address)


if __name__ == "__main__":
    unittest.main()
