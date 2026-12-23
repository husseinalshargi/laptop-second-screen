"""The code that a person reads on one laptop and types on the other."""
import unittest

from laptop_second_screen.network.pairing import LETTERS, key_from, new_code


class PairingTest(unittest.TestCase):
    def test_every_code_is_new_and_easy_to_read(self):
        codes = {new_code() for _ in range(200)}
        self.assertEqual(len(codes), 200)
        for code in codes:
            self.assertRegex(code, r"^[0-9A-Z]{4}-[0-9A-Z]{4}-[0-9A-Z]{4}$")
            self.assertFalse(set(code) & set("ILOU"))

    def test_the_way_of_typing_does_not_matter(self):
        key = key_from("K1QM-2XR0-9HTB")
        self.assertEqual(len(key), 32)
        for typed in ("k1qm-2xr0-9htb", "K1QM2XR09HTB", " k1qm 2xr0 9htb ", "KIQM-2XRO-9HTB", "klqm-2xro-9htb"):
            self.assertEqual(key_from(typed), key, typed)

    def test_another_code_gives_another_key(self):
        self.assertNotEqual(key_from("K1QM-2XR0-9HTB"), key_from("K1QM-2XR0-9HTC"))

    def test_incomplete_codes_are_refused(self):
        for typed in ("", "K1QM", "K1QM-2XR0-9HT", "K1QM-2XR0-9HTB-1", "K1QM-2XR0-9HT!", "K1QM-2XR0-9HTU"):
            self.assertIsNone(key_from(typed), typed)

    def test_a_code_has_enough_letters_to_be_safe(self):
        self.assertGreaterEqual(len(LETTERS) ** 12, 2 ** 60)


if __name__ == "__main__":
    unittest.main()
