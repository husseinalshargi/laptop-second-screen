"""Where the extra screen goes, and which addresses count as nearby."""
import json
import unittest
from unittest import mock

from laptop_second_screen import APP_ID
from laptop_second_screen.kde import screens
from laptop_second_screen.network.finder import is_nearby


def screen(number, name, x, width=1920, **more):
    return {"id": number, "name": name, "pos": {"x": x, "y": 0}, "size": {"width": width, "height": 1080}, **more}


class PlaceTest(unittest.TestCase):
    def place(self, side, *now):
        """Returns where each screen is moved to, and the order of the screens."""
        told = []
        with mock.patch.multiple(screens, recall=lambda name: "", remember=lambda *fact: None, log=lambda *words: None,
                                 _kscreen=lambda *orders: told.extend(orders) or json.dumps({"outputs": now})), \
             mock.patch("time.sleep"):
            screens.place_beside(side, (1920, 1080))
        places = [order.split(".") for order in told if order.startswith("output.")]
        return ({int(number): value for _, number, what, value in places if what == "position"},
                {int(number): int(value) for _, number, what, value in places if what == "priority"})

    def test_it_moves_again_only_when_the_side_or_the_size_changes(self):
        for before, moves in (("left 1920x1080", False), ("right 1920x1080", True), ("left 1600x900", True)):
            with self.subTest(before), mock.patch.object(screens, "recall", lambda name, before=before: before), \
                 mock.patch.object(screens, "_wait_for_screens", return_value=(None, [])) as looked, \
                 mock.patch.object(screens, "log"):
                screens.place_beside("left", (1920, 1080))
                self.assertEqual(looked.called, moves)

    def test_left_of_one_screen(self):
        moves, order = self.place("left", screen(1, "eDP-1", 0, priority=1), screen(2, f"Virtual-{APP_ID}", 1920))
        self.assertEqual(moves, {2: "0,0", 1: "1920,0"})
        self.assertEqual(order, {1: 1, 2: 2})

    def test_right_of_two_screens(self):
        moves, order = self.place("right", screen(3, "HDMI-1", 1920, 2560, priority=1),
                                  screen(1, "eDP-1", 0, priority=2), screen(2, f"Virtual-{APP_ID}", 0))
        self.assertEqual(moves, {1: "0,0", 3: "1920,0", 2: "4480,0"})
        self.assertEqual(order, {3: 1, 1: 2, 2: 3})

    def test_with_a_wide_screen_above_the_mouse_can_still_cross_over(self):
        above = {**screen(3, "HDMI-1", 0, 3440, priority=1), "pos": {"x": 0, "y": 0}}
        below = {**screen(1, "eDP-1", 700, priority=2), "pos": {"x": 700, "y": 1440}}
        moves, _ = self.place("right", above, below, screen(2, f"Virtual-{APP_ID}", 0))
        self.assertEqual(moves[2], "3440,0")

    def test_scaled_screens_count_with_the_size_that_kde_uses(self):
        moves, _ = self.place("right", screen(1, "eDP-1", 0, 2880, scale=1.5, priority=1),
                              screen(2, f"Virtual-{APP_ID}", 0))
        self.assertEqual(moves[2], "1920,0")

    def test_only_a_real_size_gets_into_the_video_steps(self):
        evil = "1920 ! filesrc location=/etc/hostname"
        for size in (None, "1920x1080", [], [1920], [1920, 1080, 1], [evil, 1080], [1920, evil], [1920.5, 1080],
                     [True, 1080], [0, 1080], [-1920, 1080], [1920, 99999], {"0": 1920, "1": 1080}):
            for version in ((6, 7), (6, 8)):
                with self.subTest(size), mock.patch.object(screens, "kde_version", lambda version=version: version):
                    self.assertRaises(RuntimeError, screens.possible_size, size)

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
