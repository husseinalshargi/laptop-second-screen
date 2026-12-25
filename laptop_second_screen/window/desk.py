"""What the window shows and what it can do. It shows a desk, with this laptop and the ones that it is paired with."""
import time

from .. import __version__, status
from ..kde import screens
from ..kde.changes import toggle_keys
from ..laptops import Laptop, all_laptops, new_laptop
from ..network import pairing
from ..settings import DEFAULTS, SetupProblem, others_may_click
from ..setup import services

# What the window says under a laptop
SENTENCES = {
    status.OFF: "Off",
    status.WAITING: "Not here at the moment",
    status.ASKING: "KDE asks for your permission",
    status.ON: "On",
    status.PROBLEM: "Does not work",
}
MORE = {status.STARTING: "Connecting", status.FOUND: "Connecting", status.BREAK: "Connecting again"}

# The same for a laptop that this one has never met
LOOKING = "Looking for the other laptop"
FIRST_TIME = {status.OTHER_CODE: "The other laptop has a different code",
              status.FOUND: "Found it. Now KDE asks for permission on the other laptop."}


class Desk:
    def __init__(self):
        # The code of the laptop that is being added. It is only kept here and never on the disk,
        # so after a restart nobody can type it anymore.
        self._code = ""
        for laptop in _strangers():
            if laptop.role() == "main":
                services.delete(laptop)
        self._known = _known()

    def look(self):
        """Everything that the window needs to know."""
        if not _strangers():
            self._code = ""

        # When somebody has typed the code, both have met. From now on, this laptop does what that code was for.
        before, self._known = self._known, _known()
        for number in self._known - before:
            services.choose(Laptop(number).role())
            _replace_older(Laptop(number))
        return {
            "page": self._page(),
            "code": self._code,
            "laptops": [_describe(laptop) for laptop in all_laptops()],
            "keys": toggle_keys(),
            "autostart": services.starts_with_desktop(),
            "quality": _quality(),
            "control": others_may_click(),
            "version": __version__,
        }

    def _page(self):
        """What the window opens with. A pairing that is going on comes before what this laptop does already."""
        typed = any(laptop.role() == "second" for laptop in _strangers())
        return "receive" if not self._code and (typed or services.mode() == "second") else "share"

    def add(self):
        """Makes a new code. The laptop where it is typed becomes the next second screen."""
        self.cancel()
        code = pairing.new_code()
        _pair(code, role="main", side=_free_side(), max_mbit=_quality())
        self._code = code

    def cancel(self):
        """Takes the code back. Nobody has used it yet."""
        self._code = ""
        for laptop in _strangers():
            services.delete(laptop)

    def join(self, code):
        """Makes this laptop a second screen. Returns what is wrong with the code, or nothing."""
        key = pairing.key_from(code)
        if not key:
            return "The code has 12 letters and numbers."
        if self._code and key == pairing.key_from(self._code):
            return "This is the code of this laptop. Type it on the other one."

        # KEEP this. This laptop would find itself with its own code, and then say that the other one is wrong.
        self.cancel()

        # This laptop shows one picture, so it can only be the second screen of one other laptop
        for laptop in all_laptops():
            if laptop.role() == "second":
                services.delete(laptop)
        _pair(code, role="second")
        return ""

    def turn(self, number, on):
        services.turn(Laptop(int(number)), on == "on")

    def autostart(self, on):
        services.start_with_desktop(on == "on")

    def quality(self, mbit):
        """How much of the network each picture may use. It is the same for all laptops and works at once."""
        for laptop in all_laptops():
            if laptop.role() == "main" and laptop.settings()["max_mbit"] != int(mbit):
                laptop.save(max_mbit=int(mbit))
                services.use_new_settings(laptop)

    def control(self, on):
        services.let_others_click(on == "on")

    def move(self, number, side):
        """The extra screen belongs on the other side now. arrange() moves it."""
        Laptop(int(number)).save(side=side)

    def arrange(self):
        """Puts the extra screens on their sides, after one has come, gone or moved. This takes some seconds."""
        for _ in range(20):
            # KEEP looking at the laptops again every time, because the next one may come or go meanwhile
            sides = {}
            for laptop in all_laptops():
                mine, (doing, more) = _settings(laptop), status.read(laptop)
                if mine["role"] == "main" and (doing == status.ON or more == status.BREAK):
                    sides[laptop.id] = mine["side"]
            if not sides or screens.arrange(sides):
                return
            time.sleep(0.25)

    def remove(self, number):
        services.delete(Laptop(int(number)))


def _pair(code, role, **settings):
    # The first pairing already says what this laptop is for. Later, the mode only changes when both have met.
    if not _known():
        services.choose(role)
    laptop = new_laptop()
    laptop.save_key(pairing.key_from(code))
    laptop.save(role=role, **settings)
    services.add(laptop)


def _replace_older(laptop):
    """The same laptop was maybe here before with another code. That one is worth nothing anymore, so take its place."""
    name = laptop.recall("announced")
    for older in all_laptops():
        if name and older.number != laptop.number and older.recall("announced") == name:
            laptop.save(side=_settings(older)["side"])
            services.delete(older)


def _known():
    """The numbers of all laptops that this one has met."""
    return {laptop.number for laptop in all_laptops() if _settings(laptop)["name"]}


def _strangers():
    """Laptops that share a code with this one, but have never met it."""
    return [laptop for laptop in all_laptops() if not _settings(laptop)["name"]]


def _quality():
    return next((mine["max_mbit"] for mine in map(_settings, all_laptops()) if mine["role"] == "main"),
                DEFAULTS["max_mbit"])


def _free_side():
    sides = {mine["side"] for mine in map(_settings, all_laptops()) if mine["role"] == "main"}
    return "left" if sides == {"right"} else "right"


def _describe(laptop):
    mine, (doing, more) = _settings(laptop), status.read(laptop)

    sentence = SENTENCES[doing]
    if doing == status.WAITING:
        sentence = MORE.get(more, sentence) if mine["name"] else FIRST_TIME.get(more, LOOKING)
    elif doing == status.PROBLEM and more:
        # The details are what matters
        sentence = more
    return {"number": laptop.number, "role": mine["role"], "name": mine["name"], "side": mine["side"],
            "doing": doing, "text": sentence}


def _settings(laptop):
    """The settings of a laptop. With a mistake in the file, the window still has to show something."""
    try:
        return laptop.settings()
    except SetupProblem:
        return {**DEFAULTS, "role": "main", "name": f"Laptop {laptop.number}"}
