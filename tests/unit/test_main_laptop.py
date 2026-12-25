"""What the main laptop does when the second one comes and goes, when something fails, and when the user says stop."""
import itertools
import math
import unittest
from unittest import mock

from laptop_second_screen.main_laptop import service, sharing
from laptop_second_screen.main_laptop.portal import PermissionDenied
from laptop_second_screen.main_laptop.sharing import CHANGED, ENDED_BY_USER
from laptop_second_screen.settings import SetupProblem
from laptop_second_screen.setup import services
from laptop_second_screen.status import BREAK, PROBLEM, STARTING, WAITING
from laptop_second_screen.video import encoders


class Screen:
    """A stand-in for the extra screen. It remembers when it was closed."""

    def __init__(self, clock):
        self.clock, self.opened, self.closed = clock, False, []
        self.user_stops_it = self.kde_crashes = math.inf

    def is_open(self):
        return self.opened

    def has_ended(self):
        return self.opened and self.clock[0] > self.user_stops_it

    def has_crashed(self):
        return self.opened and self.clock[0] > self.kde_crashes

    def close(self):
        if self.opened:
            self.closed.append(self.clock[0])
        self.opened = False


class LoopTest(unittest.TestCase):
    def run_loop(self, *story, user_stops_it=math.inf, kde_crashes=math.inf, pictures=(), **link):
        """Plays a story. Each part is None (nobody there), a reason, an error, or an error after some seconds.

        `pictures` has the number of pictures for the first connections. `link` can have a goodbye or a problem.
        Returns the waiting times and the messages to the user.
        """
        waits, messages, parts, clock = [], [], list(story), [0]
        self.shared, self.told, self.searched, self.screen = 0, [], [], Screen(clock)
        self.screen.user_stops_it, self.screen.kde_crashes = user_stops_it, kde_crashes

        def share(_laptop, _link, screen, _broken):
            self.shared += 1
            screen.opened = True
            seconds, what = parts[0] if isinstance(parts[0], tuple) else (1, parts[0])
            clock[0] += seconds
            if isinstance(what, Exception):
                raise what
            return what

        def find(_laptop, everywhere):
            self.searched.append(everywhere)
            sent = pictures[self.shared] if self.shared < len(pictures) else 9
            return parts[0] and mock.Mock(**{"pictures": sent, "slowest": 0, "goodbye": False, "problem": "", **link})

        def wait(seconds):
            waits.append(seconds)
            clock[0] += seconds
            parts.pop(0)

        with mock.patch.object(services, "turn") as self.turned, \
             mock.patch.multiple(service, find=find, share=share, ExtraScreen=lambda *_: self.screen,
                                 STOP=mock.Mock(is_set=lambda: not parts, wait=wait), session_bus=lambda: None,
                                 time=mock.Mock(monotonic=lambda: clock[0]), log=lambda *words: None,
                                 pipeline=mock.Mock(), tell=lambda *words: self.told.append(words),
                                 notify=lambda title, text: messages.append(text)):
            service.run(mock.Mock())
        return waits, messages

    def test_it_keeps_looking(self):
        waits, messages = self.run_loop(None, None, "stopped", None)
        self.assertEqual(waits, [5, 5, 1, 5])
        self.assertEqual(messages, [])

    def test_after_a_break_the_screen_stays_and_the_search_is_quick(self):
        waits, _ = self.run_loop((600, OSError("no network")), None, None, (600, OSError("no network")), None)
        self.assertEqual(waits, [1, 1, 1, 1, 1])
        self.assertEqual(self.searched[1:3], [True, True])
        self.assertEqual(self.screen.closed, [1205])  # only at the end of the story
        self.assertEqual(self.told, [(WAITING, STARTING), (WAITING, BREAK), (WAITING, BREAK)])

    def test_new_settings_are_only_a_short_break(self):
        waits, _ = self.run_loop((3, CHANGED), (600, "stopped"))
        self.assertEqual((waits, self.screen.closed), ([1, 1], [604]))
        self.assertEqual(self.told[1], (WAITING, BREAK))

    def test_while_the_screen_waits_the_window_knows_it(self):
        """The other extra screens only get their right places when the window counts this one too."""
        self.run_loop((600, OSError("no network")), (1, OSError("no answer")), None, None, pictures=[9, 0])
        self.assertEqual(self.told[1:], [(WAITING, BREAK)] * 2)

    def test_the_screen_goes_when_nobody_comes_back(self):
        waits, _ = self.run_loop((600, OSError("no network")), *[None] * 25)
        self.assertEqual(self.screen.closed, [621])
        self.assertEqual(waits[:22], [1] * 21 + [5])
        self.assertEqual(self.told[-1], (WAITING,))

    def test_after_a_goodbye_the_screen_goes_at_once(self):
        self.run_loop((600, OSError("closed")), None, goodbye=True)
        self.assertEqual(self.screen.closed, [600])

    def test_many_short_breaks_are_still_only_breaks(self):
        """A bad network is no reason for longer and longer pauses."""
        waits, messages = self.run_loop(*[(3, OSError("no network"))] * 8)
        self.assertEqual((waits, messages), ([1] * 8, []))
        self.assertEqual(self.screen.closed, [32])  # only at the end of the story

    def test_failures_wait_longer_and_are_told_once(self):
        waits, messages = self.run_loop(*[RuntimeError("broken")] * 7, "stopped", RuntimeError("broken"))
        self.assertEqual(waits, [5, 10, 20, 40, 80, 120, 120, 1, 5])
        self.assertEqual(messages, ["broken"])

    def test_a_second_laptop_that_cannot_show_the_picture_says_so(self):
        waits, messages = self.run_loop(*[OSError("no decoder")] * 3, goodbye=True, problem="no decoder")
        self.assertEqual((waits, messages), ([5, 10, 20], ["no decoder"]))

    def test_a_second_laptop_that_never_answers_is_a_failure(self):
        """The screen must not stay open for ever then, and not flash on and off."""
        waits, messages = self.run_loop(*[(5, OSError("no answer"))] * 3, pictures=[0, 0, 0])
        self.assertEqual((waits, messages), ([5, 10, 20], ["no answer"]))
        self.assertEqual(self.screen.closed, [10, 15, 30])

    def test_when_the_user_says_stop_the_service_ends(self):
        for end in (ENDED_BY_USER, PermissionDenied()):
            with self.subTest(end):
                self.run_loop(None, end, "never shared")
                self.assertEqual(self.shared, 1)

                # Otherwise it would come back at the next sign-in, or when the app's service starts again
                self.assertEqual(self.turned.call_args[0][1:], (False,))
        self.run_loop(None, "stopped")
        self.assertFalse(self.turned.called)

    def test_the_user_can_also_say_stop_after_a_break(self):
        self.run_loop((600, OSError("no network")), None, None, "never shared", user_stops_it=601)
        self.assertEqual(self.shared, 1)

        # After a crash of KDE, it only needs a new screen
        self.run_loop((600, OSError("no network")), None, None, "shared", kde_crashes=601)
        self.assertEqual((self.shared, self.screen.closed), (2, [602, 608]))
        self.assertFalse(self.turned.called)

    def test_the_window_hears_about_problems_that_stay(self):
        self.run_loop("stopped", RuntimeError("once"), RuntimeError("twice"), "stopped")
        self.assertEqual(self.told[1:], [(WAITING,), (WAITING,), (PROBLEM, "twice"), (WAITING,)])

    def test_the_window_hears_once_that_nobody_is_there(self):
        self.run_loop(None, None, None, "stopped")
        self.assertEqual(self.told, [(WAITING, STARTING), (WAITING,), (WAITING,)])

    def test_a_laptop_that_is_away_has_no_problem_anymore(self):
        waits, _ = self.run_loop(RuntimeError("once"), RuntimeError("twice"), None, RuntimeError("much later"))
        self.assertEqual(self.told[2:], [(PROBLEM, "twice"), (WAITING,), (WAITING,)])
        self.assertEqual(waits, [5, 10, 5, 5])


class EndTest(unittest.TestCase):
    """When the user stops sharing, KDE says so. When something breaks, only the pictures break off."""

    def ended(self, kde_says_so, pictures_break):
        """Each sign comes after this many looks, or never."""
        looks = {"kde": 0, "pictures": 0}

        def sign(name, after, answer):
            looks[name] += 1
            return answer if after is not None and looks[name] > after else None

        screen = mock.Mock(has_ended=lambda: sign("kde", kde_says_so, True), has_crashed=lambda: self.crashed)
        with mock.patch.object(sharing, "problem_with",
                               lambda *_: sign("pictures", pictures_break, "no more pictures")):
            return sharing._ended_by_user(screen, None, None)

    def setUp(self):
        self.crashed = False

    def test_nothing_happened(self):
        self.assertFalse(self.ended(None, None))

    def test_a_crash_of_kde_is_not_the_user(self):
        self.crashed = True
        self.assertRaisesRegex(RuntimeError, "crashed", self.ended, 0, 0)

    def test_the_word_of_kde_is_enough(self):
        """An older PipeWire says nothing when the pictures end."""
        self.assertTrue(self.ended(0, 0))
        self.assertTrue(self.ended(0, None))

    def test_the_pictures_may_break_off_a_moment_before(self):
        self.assertTrue(self.ended(2, 0))

    def test_without_it_something_broke(self):
        self.assertRaisesRegex(RuntimeError, "no more pictures", self.ended, None, 0)


class ShareTest(unittest.TestCase):
    """The pictures do not even begin. That can have several reasons."""

    def setUp(self):
        self.memory, self.said = {}, []

    def share(self, has_ended=False, hand=None):
        encoder, broken = mock.Mock(kind="h265"), set()
        encoder.name = "Intel chip"
        self.link = link = mock.Mock(pictures=0, address="192.168.1.20", on_hand=None)
        link.send.side_effect = lambda message: self.said.append((message["control"], link.on_hand))
        link.next_message.return_value = {"protocol": 1, "name": "kitchen", "screen": [1920, 1080], "kinds": ["h265"]}
        start = mock.Mock(side_effect=RuntimeError("no node"))
        screen = mock.Mock(has_crashed=lambda: False, has_ended=lambda: has_ended and start.called,
                           hand=lambda wanted: hand)
        with mock.patch.multiple(sharing, start=start, stop=mock.Mock(), tell=mock.Mock(),
                                 possible_size=lambda size: size, _pick_encoder=lambda *_: encoder), \
             mock.patch.object(sharing.encoders, "capture"):
            laptop = mock.Mock(recall=lambda name: self.memory.get(name, ""), remember=self.memory.__setitem__)
            self.assertRaises(PermissionDenied if has_ended else RuntimeError, sharing.share, laptop, link, screen,
                              broken)
        return broken

    def test_a_strange_second_laptop_is_only_a_failure(self):
        for hello in ({}, {"protocol": 1}, {"protocol": 1, "screen": [1920, 1080], "kinds": 7}):
            link = mock.Mock(**{"next_message.return_value": hello, "address": "192.168.1.20"})
            laptop = mock.Mock(recall=lambda name: "")
            with self.subTest(hello), mock.patch.object(encoders, "choose", return_value=None), \
                 mock.patch("laptop_second_screen.kde.screens.kde_version", lambda: (6, 8)):
                self.assertRaises((RuntimeError, SetupProblem), sharing.share, laptop, link, mock.Mock(), set())

    def test_the_second_laptop_hears_if_it_may_click(self):
        hand = mock.Mock()
        self.share(hand=hand)
        self.share()
        self.assertEqual(self.said, [(True, hand.do), (False, None)])

    def test_nothing_stays_pressed_after_the_end(self):
        """The connection still lives for a moment, and what comes then must not reach KDE anymore."""
        hand = mock.Mock()
        hand.let_go.side_effect = lambda: self.link.on_hand(["button", 0x110, True])
        self.share(hand=hand)
        self.assertTrue(hand.let_go.called)
        self.assertFalse(hand.do.called)

    def test_an_encoder_that_never_worked_is_out(self):
        self.assertEqual(self.share(), {"Intel chip"})

    def test_it_is_not_out_when_the_user_stops_sharing_in_this_moment(self):
        self.assertEqual(self.share(has_ended=True), set())

    def test_the_encoder_from_last_time_gets_a_second_chance(self):
        """Maybe a part of KDE has crashed. Without the best encoder, small text would be softer from now on."""
        self.memory["encoder"] = "Intel chip"
        self.assertEqual(self.share(), set())
        self.assertEqual(self.share(), {"Intel chip"})


class RecordingTest(unittest.TestCase):
    """PipeWire sometimes gives a new recorder no picture and no error."""

    def record(self, *recorders, ends_after=math.inf, crashed=False):
        """Starts one recorder after the other, and returns the one that is good. The good ones have a picture.

        The user stops sharing after this many recorders without a picture.
        """
        clock, self.stopped = itertools.count(), []
        screen = mock.Mock(has_crashed=lambda: crashed, has_ended=lambda: len(self.stopped) >= ends_after)
        with mock.patch.multiple(sharing, start=mock.Mock(side_effect=recorders), stop=self.stopped.append,
                                 has_picture=lambda recorder, _: "good" in recorder, problem_with=lambda *_: None,
                                 time=mock.Mock(monotonic=lambda: next(clock))), \
             mock.patch.object(sharing.encoders, "capture"):
            return sharing._start_recording(mock.Mock(), screen, None, None)

    def test_the_second_try_gets_one(self):
        self.assertEqual(self.record("asleep", "good"), "good")
        self.assertEqual(self.stopped, ["asleep"])

    def test_it_does_not_try_for_ever(self):
        self.assertRaisesRegex(RuntimeError, "no pictures", self.record, "one", "two", "three")
        self.assertEqual(self.stopped, ["one", "two", "three"])

    def test_a_screen_that_is_gone_is_never_recorded(self):
        """PipeWire may have given its number to something else, like a screen that another app shares."""
        self.assertRaises(PermissionDenied, self.record, "good", ends_after=0)
        self.assertRaises(PermissionDenied, self.record, "asleep", "good", ends_after=1)
        self.assertRaisesRegex(RuntimeError, "crashed", self.record, "good", crashed=True)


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
