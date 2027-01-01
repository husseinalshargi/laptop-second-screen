"""Where the extra screens go."""
import json
import unittest
from unittest import mock

from laptop_second_screen import dbus
from laptop_second_screen.kde import screens
from laptop_second_screen.laptops import Laptop

# KDE calls the extra screens like this
FIRST, SECOND, THIRD = (f"Virtual-virtual-xdp-kde-{Laptop(number).id}" for number in (1, 2, 3))


def screen(number, name, x, width=1920, **more):
    return {"id": number, "name": name, "pos": {"x": x, "y": 0}, "size": {"width": width, "height": 1080}, **more}


class Desktop:
    """A stand-in for KDE. It has screens, and it moves them when somebody tells it to."""

    def __init__(self, *now, soon=None):
        """`soon` are the screens right after the first look, because one more has come in this moment."""
        self.now, self.soon, self.orders = list(now), soon, []

    def __call__(self, *orders):
        if orders == ("-j",):
            seen, self.now, self.soon = self.now, self.soon or self.now, None
            return json.dumps({"outputs": seen})
        for order in orders:
            _, number, what, *value = order.split(".")
            moved, value = next(screen for screen in self.now if screen["id"] == int(number)), "".join(value)
            if what == "enable":
                moved["enabled"] = True
            elif what == "position":
                x, y = map(int, value.split(","))
                moved["pos"] = {"x": x, "y": y}
            else:
                moved["priority"] = int(value)
            self.orders.append(order)
        return ""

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
            self.done = screens.arrange({Laptop(number).id: side for number, side in enumerate(sides, 1) if side})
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

    def test_a_new_monitor_behind_an_extra_screen_leaves_no_hole(self):
        """KDE puts every new screen on the right of all the others."""
        desktop = Desktop(screen(1, "eDP-1", 0, priority=1), screen(2, FIRST, 1920), screen(3, "HDMI-1", 3840, 2560))
        self.arrange(desktop, "right")
        self.assertEqual(desktop.places(), {1: (0, 0), 3: (1920, 0), 2: (4480, 0)})

        desktop = Desktop(screen(1, "eDP-1", 1920, priority=1), screen(2, FIRST, 0), screen(3, SECOND, 3840),
                          screen(4, "HDMI-1", 5760))
        self.arrange(desktop, "left", "right")
        self.assertEqual(desktop.places(), {2: (0, 0), 1: (1920, 0), 4: (3840, 0), 3: (5760, 0)})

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

    def test_two_laptops_that_take_turns(self):
        """For KDE they are the same screen, so each one comes up where the other one was."""
        def alone(name, x):
            return Desktop(screen(1, "eDP-1", 1920 - x, priority=1), screen(2, name, x))

        self.assertTrue(self.arrange(alone(FIRST, 1920), "left"))
        self.assertTrue(self.arrange(alone(SECOND, 0), None, "right"))
        desktop = alone(FIRST, 1920)
        self.arrange(desktop, "left")
        self.assertEqual(desktop.places(), {2: (0, 0), 1: (1920, 0)})

        # As long as nobody else comes, KDE remembers it, also what the user has changed there
        self.assertFalse(self.arrange(alone(FIRST, 0), "left"))

    def test_two_laptops_that_were_on_together_take_turns(self):
        """From then on, KDE knows them apart and remembers the place of each one, also what the user has changed."""
        def alone(name, down=0):
            extra = screen(2, name, 1920)
            extra["pos"]["y"] = down
            return Desktop(screen(1, "eDP-1", 0, priority=1), extra)

        self.arrange(Desktop(screen(1, "eDP-1", 0, priority=1), screen(2, FIRST, 1920), screen(3, SECOND, 3840)),
                     "right", "right")
        self.arrange(alone(FIRST), "right")
        self.arrange(alone(SECOND), None, "right")
        self.assertFalse(self.arrange(alone(FIRST, down=300), "right"))

    def test_kde_needs_a_moment_to_add_or_remove_a_screen(self):
        both = screen(1, "eDP-1", 0, priority=1), screen(2, FIRST, 1920), screen(3, SECOND, 3840)
        for now, sides in ((both, ["left"]), (both[:2], ["left", "left"]), ([], ["left"])):
            self.assertFalse(self.arrange(Desktop(*now), *sides))
            self.assertFalse(self.done)
        self.arrange(Desktop(*both), "left", "left")
        self.assertTrue(self.done)

    def test_when_kde_refuses_the_next_time_tries_again(self):
        both = screen(1, "eDP-1", 0, priority=1), screen(2, FIRST, 1920)
        self.arrange(Desktop(*both), "left")

        # Somebody pulls out a cable in the same moment, for example, so nobody knows what KDE has kept
        stubborn = mock.Mock(return_value=json.dumps({"outputs": both}))
        with mock.patch.object(screens, "_kscreen", stubborn):
            screens.arrange({Laptop(1).id: "right"})
        self.assertTrue(self.arrange(Desktop(*both), "left"))

    def test_another_screen_that_comes_in_this_moment(self):
        """All screens have other numbers then, so the orders move the wrong ones, and KDE remembers that."""
        def three():
            return [screen(1, "eDP-1", 1920, priority=1), screen(2, FIRST, 3840), screen(3, SECOND, 0)]

        self.arrange(Desktop(*three()), "right", "left")
        desktop = Desktop(screen(1, "eDP-1", 0, priority=1), screen(2, SECOND, 1920), soon=three())
        self.arrange(desktop, None, "left")
        self.assertEqual(desktop.places(), {1: (1920, 0), 2: (0, 0), 3: (0, 0)})
        self.assertFalse(self.done, "it has to look again")
        self.arrange(desktop, "right", "left")
        self.assertEqual(desktop.places(), {3: (0, 0), 1: (1920, 0), 2: (3840, 0)})
        self.assertTrue(self.done)

        # KDE has never moved the set from before, so that one needs it, too
        self.assertTrue(self.arrange(Desktop(screen(1, "eDP-1", 0, priority=1), screen(2, SECOND, 1920)), None, "left"))

    def turn_own_on(self, desktop, lid_is_closed=False):
        with mock.patch.multiple(screens, _kscreen=desktop, _lid_is_closed=lambda: lid_is_closed):
            return screens.turn_own_on()

    def test_the_own_screen_does_not_go_off_for_the_extra_one(self):
        """After sleep, KDE sometimes still thinks that the lid is closed. Then it also puts both into one place."""
        self.arrange(Desktop(screen(1, "eDP-1", 0, priority=1), screen(2, FIRST, 1920)), "right")
        desktop = Desktop(screen(1, "eDP-1", 0, priority=1, enabled=False), screen(2, FIRST, 0, priority=2))
        self.assertTrue(self.turn_own_on(desktop))
        self.assertTrue(desktop.now[0]["enabled"])
        self.arrange(desktop, "right")
        self.assertEqual(desktop.places(), {1: (0, 0), 2: (1920, 0)})

    def test_when_an_extra_screen_is_gone(self):
        desktop = Desktop(screen(1, "eDP-1", 0), screen(2, SECOND, 1920, enabled=False))
        with mock.patch.object(screens, "_kscreen", desktop):
            self.assertEqual([screens.is_gone(Laptop(number).id) for number in (1, 2)], [True, False])

    def test_a_screen_that_is_off_for_a_good_reason_stays_off(self):
        off, extra = screen(1, "eDP-1", 0, enabled=False), screen(2, FIRST, 0)
        for lid_is_closed, now in ((True, [off, extra]), (False, [off, extra, screen(3, "HDMI-1", 1920)]),
                                   (False, [screen(1, "eDP-1", 0), extra]), (False, [extra]), (False, [])):
            with self.subTest(now, lid_is_closed=lid_is_closed):
                desktop = Desktop(*now)
                self.assertFalse(self.turn_own_on(desktop, lid_is_closed))
                self.assertEqual(desktop.orders, [])

    def test_with_a_wide_screen_above_the_mouse_can_still_cross_over(self):
        above = {**screen(3, "HDMI-1", 0, 3440, priority=1), "pos": {"x": 0, "y": 0}}
        below = {**screen(1, "eDP-1", 700, priority=2), "pos": {"x": 700, "y": 1440}}
        desktop = Desktop(above, below, screen(2, FIRST, 0))
        self.arrange(desktop, "right")
        self.assertEqual(desktop.places()[2], (3440, 0))

    def test_another_scale_leaves_no_hole(self):
        """KDE keeps the old place of the extra screen. The main screen now ends before that, or reaches into it."""
        def at(scale):
            return Desktop(screen(1, "eDP-1", 0, scale=scale, priority=1), screen(2, FIRST, 1920))

        self.arrange(at(1), "right")
        self.assertFalse(self.arrange(at(1), "right"))
        desktop = at(1.5)
        self.arrange(desktop, "right")
        self.assertEqual(desktop.places()[2], (1280, 0))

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


if __name__ == "__main__":
    unittest.main()
