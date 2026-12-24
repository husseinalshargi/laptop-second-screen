"""The laptops that this one is paired with. Each has its own number, and with it its own folder, service and ID."""
import itertools
import os
import re
import shutil

from . import APP_ID, files, settings


class Laptop:
    """One paired laptop. It exists once it has a key."""

    def __init__(self, number):
        self.number = number

        # KEEP a different ID for each laptop. KDE saves the permission and the place of an extra screen under it,
        # and two screens with the same ID get mixed up.
        self.id = f"{APP_ID}.Laptop{number}"

        # KEEP this form. KDE reads the ID from the name of the service, for the permission and for System Monitor.
        self.service = f"app-{self.id}.service"

        # The settings and the key are in one folder, and what the app remembers is in another one
        self._own = f"laptop-{number}"
        self._settings = f"{files.CONFIG}/{self._own}/settings.json"
        self._key = f"{files.CONFIG}/{self._own}/secret"

    def settings(self):
        return settings.load(self._settings)

    def role(self):
        """What this laptop is for the other one, "main" or "second". Empty when the settings have a mistake."""
        try:
            return self.settings()["role"]
        except settings.SetupProblem:
            return ""

    def save(self, **changed):
        settings.save(self._settings, **changed)

    def meet(self, name):
        """Both laptops have found each other. From now on they belong together, and this one is known by its name."""
        # The other laptop sends its name, so it can be anything, also a piece of a web page
        name = re.sub("[<>]", "", name)[:60] if name and isinstance(name, str) else "The other laptop"
        if self.settings()["name"] != name:
            self.save(name=name)

    def key(self):
        """The secret key that both laptops share, or None.

        KEEP it out of logs and messages. Whoever has it can see the screen.
        """
        try:
            with open(self._key, encoding="ascii") as file:
                key = bytes.fromhex(file.read().strip())
        except (OSError, ValueError):
            return None

        # Somebody could guess a short key
        return key if len(key) >= 32 else None

    def save_key(self, key):
        files.write_private(self._key, key.hex())

    def is_on(self):
        """What the user wants. What the service is really doing is in status.py."""
        return self.recall("switch") != "off"

    def switch(self, on):
        self.remember("switch", "on" if on else "off")

    def recall(self, name):
        return files.recall(f"{self._own}/{name}")

    def remember(self, name, text):
        files.remember(f"{self._own}/{name}", text)

    def delete(self):
        """Deletes the key, the settings and everything that the app remembers about this laptop."""
        for folder in (files.CONFIG, files.STATE):
            shutil.rmtree(f"{folder}/{self._own}", ignore_errors=True)


def all_laptops():
    """Every paired laptop, the first one first."""
    names = os.listdir(files.CONFIG) if os.path.isdir(files.CONFIG) else []
    numbers = sorted(int(found[1]) for name in names if (found := re.fullmatch(r"laptop-(\d+)", name)))
    return [laptop for laptop in map(Laptop, numbers) if laptop.key()]


def new_laptop():
    """A laptop with the first free number."""
    taken = {laptop.number for laptop in all_laptops()}
    return Laptop(next(number for number in itertools.count(1) if number not in taken))
