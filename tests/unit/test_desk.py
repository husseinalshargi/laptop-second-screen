"""What the window shows and does: adding laptops, typing codes, switches and sides."""
import json
import unittest
from unittest import mock

from stand_ins import Computer

from laptop_second_screen import files, status
from laptop_second_screen.laptops import Laptop, all_laptops
from laptop_second_screen.network import pairing
from laptop_second_screen.window import desk, service


class DeskTest(unittest.TestCase):
    def setUp(self):
        self.computer = Computer(self)
        self.desk = desk.Desk()

    def meet(self, number, name="kitchen"):
        """The other laptop comes for the first time and tells its name."""
        Laptop(number).save(name=name)

    def shown(self):
        return [(laptop["name"], laptop["doing"], laptop["text"]) for laptop in self.desk.look()["laptops"]]

    def test_both_laptops_get_the_same_key_from_the_code(self):
        self.desk.add()
        code = self.desk.look()["code"]
        self.assertRegex(code, r"^\w{4}-\w{4}-\w{4}$")
        self.assertEqual(Laptop(1).settings()["role"], "main")
        self.assertIn(Laptop(1).service, self.computer.running)

        # The same computer now plays the other laptop. Small letters and spaces are fine.
        key = Laptop(1).key()
        self.desk.cancel()
        self.assertEqual(self.desk.join(code.lower().replace("-", " ")), "")
        self.assertEqual((Laptop(1).settings()["role"], Laptop(1).key()), ("second", key))

    def test_people_may_click_add_on_both_laptops(self):
        """The second one would find itself with its own code, and say that the other one has a different code."""
        self.desk.add()
        self.assertIn("this laptop", self.desk.join(self.desk.look()["code"]))
        self.assertEqual(self.desk.join("K7QM-2XRD-9HTB"), "")
        self.assertEqual(self.desk.look()["code"], "")
        laptop, = all_laptops()
        self.assertEqual((laptop.role(), self.computer.running), ("second", {laptop.service}))

    def test_the_code_goes_away_when_the_laptop_comes(self):
        self.desk.add()
        self.assertTrue(self.desk.look()["code"])
        self.meet(1)
        self.assertEqual(self.desk.look()["code"], "")
        self.assertEqual(self.shown(), [("kitchen", "waiting", "Connecting")])
        self.computer.said[Laptop(1).service] = "waiting: "
        self.assertEqual(self.shown(), [("kitchen", "waiting", "Not here at the moment")])

    def test_the_same_laptop_with_a_new_code_takes_the_place_of_the_old_one(self):
        """Its user has removed the app there, for example. The old code is worth nothing then."""
        def pair(name, announced):
            self.desk.add()
            laptop = all_laptops()[-1]
            laptop.remember("announced", announced)
            laptop.meet(name)
            return self.desk.look()["laptops"]

        pair("kitchen", "kitchen 1a2b")
        self.desk.move("1", "left")
        pair("attic", "attic 3c4d")
        found = pair("kitchen", "kitchen 1a2b")
        self.assertEqual([(it["name"], it["side"]) for it in found], [("attic", "right"), ("kitchen", "left")])

        # Two different laptops may have the same name
        self.assertEqual(len(pair("kitchen", "kitchen 5e6f")), 3)

    def test_cancel_and_a_restart_leave_no_half_laptop_behind(self):
        for end in (self.desk.cancel, desk.Desk):
            with self.subTest(end):
                self.desk.add()
                self.assertEqual(len(all_laptops()), 1)
                end()
                self.assertEqual((all_laptops(), self.computer.running, self.computer.kde), ([], set(), {}))

    def test_a_typed_code_survives_a_restart(self):
        self.desk.join("K7QM-2XRD-9HTB")
        self.desk = desk.Desk()
        self.assertEqual([laptop.role() for laptop in all_laptops()], ["second"])
        self.desk.cancel()
        self.assertEqual(all_laptops(), [])

    def test_a_second_code_takes_the_first_one_back(self):
        self.desk.add()
        first = self.desk.look()["code"]
        self.desk.add()
        self.assertNotEqual(self.desk.look()["code"], first)
        self.assertEqual(len(all_laptops()), 1)

    def test_an_incomplete_code_changes_nothing(self):
        for code in ("", "K7QM-2XRD", "K7QM-2XRD-9HTU", "K7QM-2XRD-9HTBB"):
            with self.subTest(code):
                self.assertIn("12 letters", self.desk.join(code))
        self.assertEqual(self.computer.files(), [])

    def test_a_laptop_is_the_second_screen_of_one_other_laptop(self):
        self.desk.join("K7QM-2XRD-9HTB")
        self.meet(1, "study")
        self.desk.join("1234-5678-9ABC")
        self.assertEqual([laptop.key() for laptop in all_laptops()], [pairing.key_from("1234-5678-9ABC")])

    def test_the_first_laptop_stands_on_the_right_and_the_next_one_on_the_left(self):
        for number, side in ((1, "right"), (2, "left"), (3, "right")):
            self.desk.add()
            self.assertEqual(Laptop(number).settings()["side"], side)
            self.meet(number)

    def test_the_switch(self):
        self.desk.add()
        self.meet(1)
        self.desk.turn("1", "off")
        self.assertEqual(self.shown(), [("kitchen", "off", "Off")])
        self.desk.turn("1", "on")
        self.computer.said[Laptop(1).service] = "on: 1920 x 1080, Intel chip"
        self.assertEqual(self.shown(), [("kitchen", "on", "On")])

    def test_the_other_side_counts_now_or_later(self):
        self.desk.add()
        self.meet(1)
        with mock.patch.object(desk.screens, "arrange", side_effect=[False, True, True]) as arrange, \
             mock.patch("time.sleep"):
            self.desk.move("1", "left")
            self.desk.arrange()
            self.assertFalse(arrange.called)

            # KDE is not ready the first time, and after a break the screen is still there
            for said in ("on: 1920 x 1080", f"waiting: {status.BREAK}"):
                self.computer.said[Laptop(1).service] = said
                self.desk.arrange()
        self.assertEqual(arrange.mock_calls, [mock.call({Laptop(1).id: "left"})] * 3)

    def test_a_laptop_only_shares_or_only_receives(self):
        self.desk.add()
        self.meet(1)
        self.assertEqual(self.desk.look()["page"], "share")

        # While nobody has typed the code on the other side, the sharing goes on
        self.desk.join("K7QM-2XRD-9HTB")
        self.assertEqual((desk.services.mode(), self.desk.look()["page"]), ("main", "receive"))
        self.assertEqual(self.computer.running, {Laptop(1).service, Laptop(2).service})
        self.meet(2, "study")
        self.assertEqual(self.desk.look()["page"], "receive")
        self.assertEqual(self.computer.running, {Laptop(2).service})

        # Going back is one click, because it is still paired
        self.desk.turn("1", "on")
        self.assertEqual(self.desk.look()["page"], "share")
        self.assertEqual(self.computer.running, {Laptop(1).service})
        self.assertEqual([laptop.number for laptop in all_laptops()], [1, 2])

    def test_the_quality_is_the_same_for_all_and_works_at_once(self):
        self.desk.add()
        self.meet(1)
        self.desk.quality("50")
        self.assertEqual(self.desk.look()["quality"], 50)
        self.assertIn(f"systemctl --user --quiet kill --kill-whom=main --signal=USR1 {Laptop(1).service}",
                      self.computer.ran)

        # A click on the one that is in use already must not break the connection
        self.computer.ran.clear()
        self.desk.quality("50")
        self.assertFalse(any("kill" in command for command in self.computer.ran))

        # A laptop that comes later gets it too
        self.desk.add()
        self.assertEqual(Laptop(2).settings()["max_mbit"], 50)

    def test_the_second_laptops_may_only_click_after_the_switch(self):
        for number in 1, 2:
            self.desk.add()
            self.meet(number)
        self.assertFalse(self.desk.look()["control"])
        self.desk.control("on")
        self.assertTrue(self.desk.look()["control"])
        for number in 1, 2:
            self.assertIn(f"systemctl --user --quiet kill --kill-whom=main --signal=USR1 {Laptop(number).service}",
                          self.computer.ran)
        self.desk.control("off")
        self.assertFalse(self.desk.look()["control"])

    def test_when_adding_a_laptop_fails_there_is_no_code(self):
        with mock.patch.object(desk.services, "add", side_effect=OSError("the disk is full")):
            self.assertRaises(OSError, self.desk.add)
        self.assertEqual(self.desk.look()["code"], "")

    def test_the_window_says_what_is_wrong(self):
        self.desk.join("K7QM-2XRD-9HTB")
        self.assertEqual(self.shown(), [("", "waiting", desk.LOOKING)])
        self.computer.said[Laptop(1).service] = f"waiting: {status.OTHER_CODE}"
        self.assertEqual(self.shown(), [("", "waiting", "The other laptop has a different code")])
        self.computer.said[Laptop(1).service] = f"waiting: {status.FOUND}"
        self.assertIn("KDE asks for permission", self.shown()[0][2])
        self.meet(1, "study")
        for more, sentence in ((status.BREAK, "Connecting again"), (status.STARTING, "Connecting"),
                               ("", "Not here at the moment")):
            self.computer.said[Laptop(1).service] = f"waiting: {more}"
            self.assertEqual(self.shown(), [("study", "waiting", sentence)])
        self.computer.said[Laptop(1).service] = "problem: the encoder did not answer"
        self.assertEqual(self.shown(), [("study", "problem", "the encoder did not answer")])

    def test_a_mistake_in_the_settings_is_shown_and_deletes_nothing(self):
        self.desk.add()
        self.meet(1)
        files.write_private(f"{files.CONFIG}/laptop-1/settings.json", '{"side": "top"}')
        self.computer.said[Laptop(1).service] = "problem: it is not possible"
        self.assertEqual(self.shown(), [("Laptop 1", "problem", "it is not possible")])
        desk.Desk()
        self.assertEqual(len(all_laptops()), 1)


class ServiceTest(unittest.TestCase):
    """The window waits for something new. It gets an answer when there is something."""

    def setUp(self):
        self.computer, self.threads = Computer(self), []

        # KEEP the threads away. One that goes on after the test would move the real screens of this computer.
        for patch in (mock.patch.object(service, "call"), mock.patch.object(service, "log"),
                      mock.patch.object(service.threading, "Thread", lambda target, daemon: self.threads.append(target)
                                        or mock.Mock())):
            patch.start()
            self.addCleanup(patch.stop)
        self.service = service.Service(mock.Mock())

    def ask(self, method, *texts):
        call = mock.Mock()
        self.service.on_call(None, None, None, None, method, mock.Mock(unpack=lambda: texts), call)
        return call

    def answer(self, call):
        return json.loads(call.return_value.call_args[0][0].unpack()[0]) if call.return_value.called else None

    def test_a_window_that_knows_everything_waits(self):
        first = self.answer(self.ask("Next", ""))
        self.assertEqual(first["laptops"], [])
        waiting = self.ask("Next", json.dumps(first))
        self.assertIsNone(self.answer(waiting))
        self.ask("Add")
        self.assertEqual(len(self.answer(waiting)["laptops"]), 1)

    def test_the_screens_get_their_places_whenever_something_has_changed(self):
        self.threads.clear()
        self.ask("Next", "")
        self.assertEqual(self.threads, [])
        self.ask("Add")
        self.assertEqual(len(self.threads), 1)

        # The window also asks for it when a monitor was plugged in
        self.ask("Arrange")
        self.assertEqual(len(self.threads), 2)
        with mock.patch.object(self.service._desk, "arrange") as arrange:
            self.threads[-1]()
        self.assertTrue(arrange.called)

    def test_changes_of_other_services_do_not_matter(self):
        seen = json.dumps(self.answer(self.ask("Next", "")))
        waiting = self.ask("Next", seen)
        with mock.patch.object(self.service, "_look") as look:
            self.service._on_systemd(None, None, "/org/freedesktop/systemd1/unit/other_2eservice")
            self.assertFalse(look.called)
            self.service._on_systemd(None, None, "/unit/app_2dio_2egithub_2eLaptopSecondScreen_2eLaptop1_2eservice")
            self.assertTrue(look.called)
        self.assertIsNone(self.answer(waiting))

    def test_after_a_while_the_window_gets_an_answer_anyway(self):
        seen = json.dumps(self.answer(self.ask("Next", "")))
        waiting = self.ask("Next", seen)

        # The user has changed the keys in KDE meanwhile, and nobody tells the app about that
        with mock.patch.object(desk, "toggle_keys", lambda: "Meta+F9"):
            self.service._on_waited(waiting)
        self.assertEqual(self.answer(waiting)["keys"], "Meta+F9")
        self.service._on_waited(waiting)
        waiting.return_value.assert_called_once()

    def test_a_mistyped_code_comes_back_as_a_sentence(self):
        call = self.ask("Join", "K7QM")
        self.assertIn("12 letters", call.return_value.call_args[0][0].unpack()[0])

    def test_a_problem_does_not_end_the_service_and_the_user_hears_about_it(self):
        with mock.patch.object(self.service._desk, "add", side_effect=OSError("disk is full")), \
             mock.patch.object(service, "notify") as notify:
            call = self.ask("Add")
        self.assertIn("disk is full", call.return_dbus_error.call_args[0][1])
        self.assertIn("disk is full", notify.call_args[0][1])


if __name__ == "__main__":
    unittest.main()
