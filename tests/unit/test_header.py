"""The changed video header. A mistake here gives pink blocks, or a second screen that stays black."""
import unittest

from laptop_second_screen.video.header import hidden_rows, hide_rows

# Headers from a real Intel encoder, and the changed version that a real decoder showed correctly
START = b"\0\0\0\1"
VPS = bytes.fromhex("40010c01ffff2408000003009e080000030000782c09")
SPS = bytes.fromhex("4201012408000003009e08000003000078900078100220b397248db57fe00020002020000003002000000303c1")
SPS_CHANGED = bytes.fromhex("4201012408000003009e08000003000078900078100220f297397248db57fe00020002020000030002"
                            "000003003c10")
PPS = bytes.fromhex("4401c0764c0890")
PICTURE = bytes.fromhex("2601afe0f65e4a1e0fff7d00")


class HideRowsTest(unittest.TestCase):
    def test_only_the_size_header_changes(self):
        before = START.join([b"", VPS, SPS, PPS, PICTURE])
        after = START.join([b"", VPS, SPS_CHANGED, PPS, PICTURE])
        self.assertEqual(hide_rows(before, 4), after)

    def test_rows_are_added_to_what_is_hidden_already(self):
        self.assertEqual(hide_rows(hide_rows(START + SPS, 1), 3), START + SPS_CHANGED)

    def test_nothing_changes_without_a_header_or_without_rows(self):
        self.assertEqual(hide_rows(START + PICTURE, 4), START + PICTURE)
        self.assertEqual(hide_rows(START + SPS, 0), START + SPS)

    def test_the_encoder_always_gets_a_height_it_can_handle(self):
        for height in (720, 768, 800, 900, 1050, 1080, 1200, 1440, 1600, 1800, 1964, 2160):
            with self.subTest(height):
                self.assertEqual((height + 2 * hidden_rows(height)) % 16, 0)


if __name__ == "__main__":
    unittest.main()
