"""What the second laptop hears over the picture, and what it tells the main one."""
import unittest
from unittest import mock

from laptop_second_screen.network.link import HAND
from laptop_second_screen.second_laptop import ears
from laptop_second_screen.second_laptop.ears import Ears

LEFT, SHIFT, META, LETTER = 0x110, 42, 125, 30
UP_AND_DOWN, TO_THE_SIDES = 0, 1


class EarsTest(unittest.TestCase):
    def setUp(self):
        self.said = []
        for patch in (mock.patch.object(ears, "Line"), mock.patch.object(ears.threading, "Thread"),
                      mock.patch.object(ears.time, "sleep")):
            patch.start()
            self.addCleanup(patch.stop)
        self.ears = self.listen([1920, 1080], [1920, 1080])

    def listen(self, window, picture):
        return Ears(mock.Mock(send=lambda event, kind: self.said.append((*event, kind))), window, picture)

    def told(self):
        """Everything that the main laptop hears about this."""
        self.said.clear()
        self.ears.close()
        self.ears._tell()
        self.assertEqual({kind for *_event, kind in self.said} - {HAND}, set())
        return [tuple(event) for *event, _kind in self.said]

    def test_the_mouse_is_as_fast_in_the_picture_as_on_this_laptop(self):
        """KDE makes everything bigger on a screen with many pixels, and an old KDE only has one size of picture."""
        for window, picture, way in (([1920, 1080], [1920, 1080], (30, -9)), ([1280, 720], [1920, 1080], (45, -13.5)),
                                     ([2560, 1600], [1920, 1080], (22.5, -6.75))):
            with self.subTest(window=window, picture=picture):
                self.ears = self.listen(window, picture)
                self.ears.on_move(30, -9)
                self.assertEqual(self.told(), [("move", *way)])

    def test_a_fast_mouse_does_not_fill_the_network(self):
        """But a click still has to be in the right place."""
        for _ in range(10):
            self.ears.on_move(5, -1)
        self.ears.on_button(LEFT, True)
        self.ears.on_move(1, 2)
        self.assertEqual(self.told(), [("move", 50, -10), ("button", LEFT, True), ("move", 1, 2)])

    def test_the_meta_key_stays_here(self):
        """With it, the user always gets back to the windows of this laptop."""
        for key in META, LETTER:
            self.ears.on_key(key, True)
            self.ears.on_key(key, False)
        self.assertEqual(self.told(), [("key", LETTER, True), ("key", LETTER, False)])

    def test_a_shortcut_with_meta_types_nothing_on_the_main_laptop(self):
        """KDE only keeps the shortcuts that it knows, and the picture hears all others."""
        self.ears.on_key(META, True)
        self.ears.on_key(LETTER, True)
        self.assertNotIn(("key", LETTER, True), self.told())

        # The other desktop comes with Meta, too, and then nobody tells the picture when it goes up
        self.ears.on_keyboard_gone()
        self.ears.on_key(LETTER, True)
        self.assertIn(("key", LETTER, True), self.told())

    def test_when_the_picture_loses_the_keyboard_no_key_stays_pressed(self):
        """KDE does not tell the picture anymore when the finger goes up."""
        self.ears.on_key(SHIFT, True)
        self.ears.on_button(LEFT, True)
        self.ears.on_keyboard_gone()
        self.ears.on_keyboard_gone()
        self.assertEqual(self.told()[2:], [("key", SHIFT, False)])

    def test_as_long_as_a_key_is_down_the_main_laptop_hears_that_somebody_is_there(self):
        self.ears.on_key(LETTER, True)
        self.ears._link.send = send = mock.Mock(side_effect=[None, None, None, ConnectionError("the test ends here")])
        with mock.patch.object(ears, "STILL_THERE", 0.01):
            self.ears._tell()
        self.assertEqual([call.args[0] for call in send.call_args_list],
                         [("key", LETTER, True)] + 3 * [("still there",)])

    def test_scrolling_with_a_touchpad_and_with_a_wheel(self):
        self.ears.on_scroll(UP_AND_DOWN, 7.5)
        self.ears.on_scroll(TO_THE_SIDES, -2)
        self.ears.on_complete()

        # A wheel says both, and a program can do more with the second one
        self.ears.on_scroll(UP_AND_DOWN, 15)
        self.ears.on_wheel(UP_AND_DOWN, 120)
        self.ears.on_complete()
        self.ears.on_complete()
        self.assertEqual(self.told(), [("scroll", -2, 7.5), ("wheel", 0, 120)])

    def test_a_broken_connection_ends_it(self):
        self.ears.on_key(LETTER, True)
        self.ears._link.send = mock.Mock(side_effect=ConnectionError("gone"))
        self.ears._tell()


if __name__ == "__main__":
    unittest.main()
