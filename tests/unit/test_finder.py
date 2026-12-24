"""How the main laptop finds the second one, also after a new address, and who counts as nearby."""
import ssl
import unittest
from unittest import mock

from laptop_second_screen.network import finder

KEY = b"k" * 32


class WrongKey(ssl.SSLError):
    reason = "BAD_RECORD_MAC"


class FindTest(unittest.TestCase):
    """`network` says who answers at which address: "ours", "stranger" or nobody."""

    def setUp(self):
        self.memory, self.tried, self.network, self.announced = {}, [], {}, []
        self.laptop = mock.Mock(key=lambda: KEY, recall=lambda name: self.memory.get(name, ""),
                                remember=self.memory.__setitem__)
        for patch in (mock.patch.object(finder.socket, "create_connection", self.connect),
                      mock.patch.object(finder, "Link", self.link), mock.patch.object(finder, "log"),
                      mock.patch.object(finder, "_announced", lambda: self.announced)):
            patch.start()
            self.addCleanup(patch.stop)

    def connect(self, place, timeout):
        self.tried.append(place[0])
        if place[0] not in self.network:
            raise TimeoutError
        return mock.Mock(address=place[0])

    def link(self, sock, key, main):
        if self.network[sock.address] == "stranger":
            raise WrongKey
        return sock.address

    def find(self, everywhere=True):
        self.tried.clear()
        return finder.find(self.laptop, everywhere)

    def test_the_last_address_comes_first(self):
        self.memory["address"], self.network = "10.0.0.5", {"10.0.0.5": "ours"}
        self.assertEqual((self.find(), self.tried), ("10.0.0.5", ["10.0.0.5"]))

    def test_a_new_address_is_found_by_the_name(self):
        self.memory |= {"address": "10.0.0.5", "announced": "study 1234"}
        self.announced = [("attic abcd", "10.0.0.7"), ("study 1234", "10.0.0.9")]
        self.network = {"10.0.0.7": "stranger", "10.0.0.9": "ours"}
        self.assertEqual(self.find(), "10.0.0.9")
        self.assertNotIn("10.0.0.7", self.tried, "nobody bothers the other laptops")

    def test_a_new_laptop_is_found_by_its_key(self):
        self.announced = [("attic abcd", "10.0.0.7"), ("study 1234", "10.0.0.9")]
        self.network = {"10.0.0.7": "stranger", "10.0.0.9": "ours"}
        self.assertEqual(self.find(), "10.0.0.9")
        self.assertEqual(self.memory["announced"], "study 1234")

    def test_a_laptop_with_a_new_name_is_found_too(self):
        """Somebody has given the second laptop another name, so the old one is not on the network anymore."""
        self.memory |= {"address": "10.0.0.5", "announced": "study 1234"}
        self.announced, self.network = [("kitchen 1234", "10.0.0.9")], {"10.0.0.9": "ours"}
        self.assertEqual((self.find(), self.memory["announced"]), ("10.0.0.9", "kitchen 1234"))

    def test_most_looks_only_take_a_moment(self):
        self.memory["address"], self.announced = "10.0.0.5", [("study 1234", "10.0.0.9")]
        self.assertIsNone(self.find(everywhere=False))
        self.assertEqual(self.tried, ["10.0.0.5"])

    def test_nobody_waits_for_it_when_the_service_stops(self):
        self.announced = [(f"laptop {number}", f"10.0.0.{number}") for number in range(20)]
        with mock.patch.object(finder, "STOP", mock.Mock(is_set=lambda: True)):
            self.assertIsNone(self.find())
        self.assertEqual(self.tried, [])


class AnnouncementTest(unittest.TestCase):
    def setUp(self):
        self.now, self.news, self.asked = 1000.0, False, []
        bus = mock.Mock(signal_subscribe=lambda *words: setattr(self, "heard", words[-1]))
        for patch in (mock.patch.object(finder, "_system_bus", lambda: bus),
                      mock.patch.object(finder, "handle_events", self.bring_the_news),
                      mock.patch.object(finder, "call", self.answer),
                      mock.patch.object(finder, "time", mock.Mock(monotonic=lambda: self.now))):
            patch.start()
            self.addCleanup(patch.stop)
        self.announcement = finder.Announcement()

    def bring_the_news(self):
        if self.news:
            self.heard()
        self.news = False

    def answer(self, _bus, _service, path, _interface, method, *_words):
        self.asked.append((method, path))
        return [f"/entry {len(self.asked)}"]

    def look(self, seconds):
        """Returns how many announcements there are after this time."""
        self.now += seconds
        self.announcement.look_after()
        return [method for method, _path in self.asked].count("Commit")

    def test_the_network_hears_about_this_laptop_again_and_again(self):
        self.assertEqual([self.look(seconds) for seconds in (0, 30, 40, 30, 40)], [1, 1, 2, 2, 3])
        freed = [path for method, path in self.asked if method == "Free"]
        self.assertEqual(freed, [path for method, path in self.asked if method == "Commit"][:2])

    def test_it_comes_at_once_when_the_network_has_changed(self):
        """Avahi often gives this laptop another name then, and the old announcement leads nowhere."""
        self.look(0)
        self.news = True
        self.assertEqual([self.look(1), self.look(1)], [2, 2])


class NameTest(unittest.TestCase):
    def test_two_users_of_the_same_laptop_have_different_names(self):
        """Both can be paired with the same main laptop, and one may not take the place of the other one there."""
        names = []
        for user in (1000, 1001):
            with mock.patch("os.getuid", lambda user=user: user):
                names.append(finder._unique_name().rpartition(" "))
        self.assertEqual(names[0][0], names[1][0])
        self.assertNotEqual(names[0][2], names[1][2])


class NearbyTest(unittest.TestCase):
    def test_home_and_office_addresses(self):
        for address in ("192.168.1.20", "10.0.0.5", "172.16.4.1", "::ffff:192.168.1.20", "fe80::1", "fd00::5"):
            self.assertTrue(finder.is_nearby(address, "192.168.1.5"), address)

    def test_a_university_with_addresses_of_its_own(self):
        self.assertTrue(finder.is_nearby("100.64.77.3", "100.64.3.9"))

    def test_addresses_on_the_internet(self):
        for address in ("8.8.8.8", "::ffff:8.8.8.8", "2001:4860:4860::8888", "100.128.0.1"):
            self.assertFalse(finder.is_nearby(address, "192.168.1.5"), address)

    def test_some_networks_have_such_addresses_inside(self):
        """Almost every home with IPv6, for example."""
        for address, own in (("::ffff:130.60.12.7", "::ffff:130.60.12.200"),
                             ("2001:4860:1:2::7", "2001:4860:1:2:ffff::1")):
            self.assertTrue(finder.is_nearby(address, own), address)
        for address, own in (("130.60.99.7", "130.60.12.200"), ("2001:4860:1:3::7", "2001:4860:1:2::1")):
            self.assertFalse(finder.is_nearby(address, own), address)


if __name__ == "__main__":
    unittest.main()
