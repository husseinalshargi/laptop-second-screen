"""When the second laptop shows the picture, when it waits, and when it gives up."""
import unittest
from unittest import mock

from gi.repository import GLib

from laptop_second_screen.kde import windows
from laptop_second_screen.second_laptop import picture, service, showing
from laptop_second_screen.settings import SetupProblem
from laptop_second_screen.status import BREAK, FOUND, WAITING

WATCH = showing._watch


class LoopTest(unittest.TestCase):
    """Runs the real loop. Each story says what one visit of the main laptop does."""

    def setUp(self):
        self.told, self.stories = [], []
        self.stop = mock.Mock(is_set=lambda: not self.stories)
        self.picture = mock.Mock()
        patches = {"STOP": self.stop, "log": mock.Mock(), "tell": lambda *words: self.told.append(words),
                   "session_bus": mock.Mock(), "Announcement": mock.Mock(), "show": self.show,
                   "Picture": lambda bus: self.picture, "Door": lambda laptop: mock.Mock(next_guest=self.next_guest),
                   "decoders": mock.Mock(find_working=lambda: {"h264": "decoder"}), "pipeline": mock.Mock(),
                   "changes": mock.Mock()}
        patch = mock.patch.multiple(service, **patches)
        patch.start()
        self.addCleanup(patch.stop)

    def next_guest(self, seconds):
        """Nobody comes for a story without anything."""
        if self.stories[0] is None:
            self.stories.pop(0)
            return None
        self.link = mock.Mock(goodbye=False, pictures=3)
        return self.link

    def show(self, *_words):
        story = self.stories.pop(0)
        if isinstance(story, Exception):
            raise story
        if story == "goodbye":
            self.link.goodbye = True
            raise ConnectionError("it was turned off on the other laptop")
        return story

    def run_loop(self, *stories):
        self.stories = [*stories, None]
        service.run(mock.Mock())

    def test_after_a_break_the_last_picture_stays(self):
        self.run_loop(ConnectionError("the network is gone"))
        self.assertTrue(self.picture.wait.called)
        self.assertEqual(self.told, [(WAITING,), (WAITING, FOUND), (WAITING, BREAK)])

    def test_after_a_goodbye_it_goes_at_once(self):
        self.run_loop("goodbye")
        self.assertFalse(self.picture.wait.called)
        self.assertEqual(self.told[-1], (WAITING, ""))

    def test_the_main_laptop_hears_why_the_picture_cannot_be_shown(self):
        self.run_loop(RuntimeError("the video ended"))
        self.link.leave.assert_called_with("the video ended")
        self.assertFalse(self.picture.wait.called)

    def test_a_problem_with_the_desktop_is_not_the_end(self):
        self.run_loop(GLib.Error("KDE is starting again"), "stopped")
        self.assertEqual(self.stories, [])

    def test_the_network_always_knows_this_laptop(self):
        self.run_loop(None, "stopped", None)
        self.assertEqual(service.Announcement().look_after.call_count, 4)

    def test_a_laptop_that_cannot_show_video_says_so(self):
        service.decoders.find_working = lambda: {}
        self.assertRaisesRegex(SetupProblem, "cannot show", self.run_loop)

    def test_a_port_that_is_in_use_is_explained(self):
        """Another user of this laptop is signed in too, and has the same app.

        A SetupProblem would be the end. After any other error, systemd tries it again until that user is gone.
        """
        with mock.patch.object(service, "Door", side_effect=OSError(98, "Address already in use")):
            self.assertRaisesRegex(RuntimeError, "another user", self.run_loop)


class PictureTest(unittest.TestCase):
    def setUp(self):
        self.now, self.problem = 1000.0, None
        patch = mock.patch.multiple(
            picture, log=mock.Mock(), tell=mock.DEFAULT, stop=mock.DEFAULT, call=mock.Mock(return_value=(7,)),
            problem_with=lambda player: self.problem, time=mock.Mock(monotonic=lambda: self.now),
            screens=mock.DEFAULT)
        self.mocks = patch.start()
        self.addCleanup(patch.stop)
        self.picture = picture.Picture(mock.Mock())

    def is_there(self):
        self.picture.look_after()
        return self.picture.comes_from("player")

    def test_it_stays_for_a_while_after_a_break(self):
        self.picture.take("player")
        self.picture.wait()
        self.now += picture.PATIENCE - 1
        self.assertTrue(self.is_there())

        # A main laptop that comes and goes without a picture does not make it stay longer
        self.picture.wait()
        self.now += 2
        self.assertFalse(self.is_there())
        self.mocks["tell"].assert_called_once_with(WAITING)

    def test_a_new_picture_ends_the_waiting(self):
        self.picture.take("old player")
        self.picture.wait()
        self.picture.take("player")
        self.mocks["stop"].assert_called_with("old player")
        self.now += 1000
        self.assertTrue(self.is_there())

    def test_the_user_can_close_it_while_it_waits(self):
        self.picture.take("player")
        self.picture.wait()
        self.problem = "Output window was closed"
        self.assertFalse(self.is_there())

    def test_a_dark_laptop_wakes_up_like_a_monitor(self):
        """Without a picture for some minutes, KDE has switched its screen off."""
        self.picture.take("player")

        # After a short break it never was dark. And the user may switch it off while the picture is there.
        self.picture.wait()
        self.picture.take("another player")
        self.mocks["screens"].turn_on.assert_called_once()

    def test_the_line_to_kde_goes_after_the_player(self):
        """The window of the player is on it."""
        ended = []
        self.mocks["stop"].side_effect = ended.append
        self.picture.take("player", mock.Mock(close=lambda: ended.append("ears")))
        ended.clear()
        self.picture.take("another player")
        self.assertEqual(ended, ["player", "ears"])

    def test_the_laptop_only_stays_awake_for_a_picture(self):
        asked = lambda: [call.args[4] for call in picture.call.mock_calls]  # noqa: E731
        self.picture.take("player")
        self.picture.take("another player")
        self.assertEqual(asked(), ["Inhibit"])
        self.picture.close()
        self.picture.close()
        self.assertEqual(asked(), ["Inhibit", "UnInhibit"])


class ShowTest(unittest.TestCase):
    """The first words between both laptops, and a kind of video that breaks."""

    def setUp(self):
        self.able = {"h265": "decoder", "h264": "decoder"}
        self.link = mock.Mock(next_message=mock.Mock(return_value={"kind": "h265", "name": "study"}))
        patch = mock.patch.multiple(
            showing, start=mock.DEFAULT, stop=mock.DEFAULT, decoders=mock.DEFAULT, _watch=mock.DEFAULT,
            changes=mock.Mock(has_desktop=lambda: True), own_screen=lambda: ("eDP-1", [1366, 768], [1366, 768]),
            time=mock.Mock(monotonic=lambda: self.now))
        self.now, self.mocks = 1000.0, patch.start()
        self.addCleanup(patch.stop)

    def show(self):
        """The picture never comes, because the stand-in for watching the player does nothing."""
        return showing.show(mock.Mock(), self.link, mock.Mock(), self.able, picture.Picture(mock.Mock()))

    def break_after(self, seconds):
        def broken(*_words):
            self.now += seconds
            raise RuntimeError("the decoder has a problem")
        self.mocks["_watch"].side_effect = broken
        self.assertRaises(RuntimeError, self.show)

    def test_it_tells_what_this_laptop_has(self):
        self.show()
        hello = self.link.send.mock_calls[0].args[0]
        self.assertEqual((hello["screen"], hello["kinds"]), ([1366, 768], ["h265", "h264"]))

        # With a monitor beside it, KDE would take the screen where the mouse is, and maybe that one has another size
        self.mocks["decoders"].show.assert_called_with("decoder", "eDP-1")

    def test_it_only_listens_to_the_mouse_when_the_main_laptop_wants_that(self):
        with mock.patch.object(showing, "Ears") as ears:
            # A main laptop with version 1.0 does not say anything about it
            self.show()
            self.assertFalse(ears.called)
            self.link.next_message.return_value |= {"control": True, "size": [1920, 1080]}
            self.show()
        ears.assert_called_once_with(self.link, [1366, 768], [1920, 1080])
        self.assertIs(self.mocks["start"].call_args.kwargs["before"], ears.return_value.lend_line)
        ears.return_value.close.assert_called_once()

    def test_the_user_gets_the_mouse_back_before_the_video_ends(self):
        """KDE goes on with the pointer of a window that is gone, and the one of the picture is invisible."""
        self.link.next_message.return_value |= {"control": True, "size": [1920, 1080]}
        done = []
        self.mocks["stop"].side_effect = lambda player: done.append("the video ends")
        with mock.patch.object(showing, "Ears") as ears:
            ears.return_value.give_mouse_back.side_effect = lambda: done.append("the mouse is back")
            self.show()
        self.assertEqual(done, ["the mouse is back", "the video ends"])

    def test_the_line_to_kde_also_goes_when_the_player_does_not_start(self):
        self.link.next_message.return_value |= {"control": True, "size": [1920, 1080]}
        self.mocks["start"].side_effect = RuntimeError("no decoder")
        with mock.patch.object(showing, "Ears") as ears:
            self.assertRaises(RuntimeError, self.show)
        ears.return_value.close.assert_called_once()

    def test_a_missing_library_for_the_mouse_does_not_take_the_picture_away(self):
        self.link.next_message.return_value |= {"control": True, "size": [1920, 1080]}
        with mock.patch.object(showing, "Ears", side_effect=RuntimeError("a library is missing")), \
             mock.patch.object(showing, "log") as log:
            self.show()
        self.assertTrue(self.mocks["_watch"].called and log.called)

    def test_when_kde_closes_the_line_the_picture_starts_again(self):
        """The window of the picture is on it. Nobody else says that it is gone."""
        ears, player = mock.Mock(works=lambda: False), mock.Mock()
        with mock.patch.multiple(showing, handle_events=mock.DEFAULT, problem_with=lambda player: None,
                                 Gio=mock.DEFAULT), mock.patch.object(showing.STOP, "wait"):
            reason = WATCH(self.link, mock.Mock(), player, ears, mock.Mock())
        self.assertIn("KDE", reason)

    def test_every_new_picture_looks_after_the_other_windows(self):
        """After a crash, KDE's window manager does not know the script for that anymore."""
        stop = mock.Mock(is_set=mock.Mock(side_effect=[False, False, True]))
        with mock.patch.multiple(showing, STOP=stop, Gio=mock.DEFAULT, handle_events=mock.DEFAULT, tell=mock.DEFAULT,
                                 log=mock.DEFAULT, problem_with=lambda player: None, has_picture=lambda *_: True,
                                 windows=mock.DEFAULT, _switch_desktop_once=mock.DEFAULT) as mocks:
            WATCH(self.link, "bus", mock.Mock(), None, mock.Mock(comes_from=mock.Mock(side_effect=[False, True])))
        mocks["windows"].keep_visible.assert_called_once_with("bus")

    def test_the_picture_goes_on_when_kde_cannot_look_after_them(self):
        with mock.patch.object(windows, "_tell_kwin", side_effect=GLib.Error("no scripts")), \
             mock.patch.object(windows, "log") as log:
            windows.keep_visible("bus")
        self.assertTrue(log.called)

    def test_a_kind_that_breaks_at_once_is_not_offered_again(self):
        self.break_after(1)
        self.assertEqual(list(self.able), ["h264"])

    def test_a_kind_that_has_worked_is_still_good(self):
        self.break_after(60)
        self.assertEqual(list(self.able), ["h265", "h264"])


if __name__ == "__main__":
    unittest.main()
