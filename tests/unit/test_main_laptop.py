"""What the main laptop does when the second one comes and goes, when something fails, and when the user says stop."""
import unittest
from unittest import mock

from laptop_second_screen.main_laptop import service, sharing
from laptop_second_screen.main_laptop.extra_screen import PermissionDenied
from laptop_second_screen.main_laptop.sharing import ENDED_BY_USER
from laptop_second_screen.status import PROBLEM, WAITING
from laptop_second_screen.video import encoders


class LoopTest(unittest.TestCase):
    def run_loop(self, *story):
        """Plays a story. Each part is None (nobody there), a reason, an error, or an error after some seconds.

        Returns the waiting times and the messages to the user.
        """
        waits, messages, parts, clock = [], [], list(story), [0]
        self.shared, self.told = 0, []

        def share(*_):
            self.shared += 1
            seconds, what = parts[0] if isinstance(parts[0], tuple) else (1, parts[0])
            clock[0] += seconds
            if isinstance(what, Exception):
                raise what
            return what

        def wait(seconds):
            waits.append(seconds)
            parts.pop(0)

        link = {"pictures": 0, "slowest": 0}
        with mock.patch.multiple(service, find=lambda laptop, everywhere: parts[0] and mock.Mock(**link), share=share,
                                 STOP=mock.Mock(is_set=lambda: not parts, wait=wait), session_bus=lambda: None,
                                 time=mock.Mock(monotonic=lambda: clock[0]), log=lambda *words: None,
                                 pipeline=mock.Mock(), tell=lambda *words: self.told.append(words),
                                 notify=lambda title, text: messages.append(text)):
            service.run(mock.Mock())
        return waits, messages

    def test_it_keeps_looking_and_comes_back_quickly(self):
        waits, messages = self.run_loop(None, None, "stopped", (600, OSError("gone")), None)
        self.assertEqual(waits, [5, 5, 1, 1, 5])
        self.assertEqual(messages, [])

    def test_failures_wait_longer_and_are_told_once(self):
        waits, messages = self.run_loop(*[RuntimeError("broken")] * 7, "stopped", RuntimeError("broken"))
        self.assertEqual(waits, [5, 10, 20, 40, 80, 120, 120, 1, 5])
        self.assertEqual(messages, ["broken"])

    def test_a_second_laptop_that_leaves_right_away_counts_as_a_failure(self):
        waits, _ = self.run_loop(*[(3, OSError("gone"))] * 3)
        self.assertEqual(waits, [5, 10, 20])

    def test_when_the_user_says_stop_the_service_ends(self):
        for end in (ENDED_BY_USER, PermissionDenied()):
            with self.subTest(end):
                self.run_loop(None, end, "never shared")
                self.assertEqual(self.shared, 1)

    def test_the_window_hears_about_problems_that_stay(self):
        self.run_loop("stopped", RuntimeError("once"), RuntimeError("twice"), "stopped")
        self.assertEqual(self.told, [(WAITING,), (WAITING,), (WAITING,), (PROBLEM, "twice"), (WAITING,)])


class EndTest(unittest.TestCase):
    """When the user stops sharing, KDE says so and the pictures break off. When something breaks, only one happens."""

    def ended(self, kde_says_so, pictures_break):
        """Each sign comes after this many looks, or never."""
        looks = {"kde": 0, "pictures": 0}

        def sign(name, after, answer):
            looks[name] += 1
            return answer if after is not None and looks[name] > after else None

        screen = mock.Mock(has_ended=lambda: sign("kde", kde_says_so, True))
        with mock.patch.object(sharing, "problem_with",
                               lambda *_: sign("pictures", pictures_break, "no more pictures")):
            return sharing._ended_by_user(screen, None, None)

    def test_nothing_happened(self):
        self.assertFalse(self.ended(None, None))

    def test_both_signs_mean_the_user_in_any_order(self):
        self.assertTrue(self.ended(0, 0))
        self.assertTrue(self.ended(0, 2))
        self.assertTrue(self.ended(2, 0))

    def test_one_sign_means_that_something_broke(self):
        self.assertRaisesRegex(RuntimeError, "no more pictures", self.ended, None, 0)
        self.assertRaisesRegex(RuntimeError, "KDE ended", self.ended, 0, None)


class EncoderChoiceTest(unittest.TestCase):
    def choose(self, kinds, working, broken=(), last=""):
        """Returns the chosen encoder's name, and the names of the ones that were tried."""
        tried = []
        with mock.patch.object(encoders, "can_encode",
                               lambda encoder: tried.append(encoder.name) or encoder.name in working):
            chosen = encoders.choose(kinds, set(broken), last, meanwhile=lambda: None)
        return chosen and chosen.name, tried

    def test_the_best_one_that_works_is_used(self):
        self.assertEqual(self.choose(["h265-444", "h264"], {"NVIDIA chip, full colour", "processor"})[0],
                         "NVIDIA chip, full colour")

    def test_only_kinds_that_the_second_laptop_can_show_count(self):
        self.assertEqual(self.choose(["h264"], {"Intel chip, full colour", "processor"})[0], "processor")

    def test_broken_ones_are_skipped(self):
        everything = {encoder.name for encoder in encoders.ENCODERS}
        chosen, _ = self.choose(["h265-444", "h265"], everything, broken={"Intel chip, full colour"})
        self.assertEqual(chosen, "Intel chip")

    def test_the_one_from_last_time_needs_no_test(self):
        last = "Intel chip, full colour"
        self.assertEqual(self.choose(["h265-444"], set(), last=last), (last, []))

    def test_nothing_works(self):
        self.assertEqual(self.choose(["h264"], set())[0], None)


if __name__ == "__main__":
    unittest.main()
