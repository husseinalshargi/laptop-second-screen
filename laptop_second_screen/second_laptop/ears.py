"""Hears what the user of the second laptop does with the mouse and the keyboard over the picture.

The main laptop then does the same, as if this mouse and this keyboard were plugged in there.
"""
import queue
import threading
import time
from contextlib import suppress

from ..network.link import HAND
from .wayland import Line

# KEEP these keys here. With them, the user can always get back to this laptop's own windows.
META_KEYS = 125, 126

# Several of these in a row are the same as one that goes further
WAYS = "move", "scroll", "wheel"
END = ("end",)

# Seconds between two packets. A fast mouse moves a thousand times a second, and that would fill the Wi-Fi.
PAUSE = 0.008

# As long as a key is down, the main laptop hears from us at least this often. See hand.py for the reason.
STILL_THERE = 0.2


class Ears:
    """Listens from now on, until close()."""

    def __init__(self, link, window, picture):
        """`window` and `picture` are sizes. The picture is as big as it can be in the window."""
        self._link = link

        # The mouse is as fast in the picture as it is on this laptop
        self._zoom = min(window[0] / picture[0], window[1] / picture[1])

        # What is pressed at the moment, and how far the user has scrolled since the last complete event
        self._pressed, self._meta = set(), False
        self._scrolled, self._turned = [0, 0], [0, 0]

        self._heard = queue.SimpleQueue()
        self._line = Line(self)
        threading.Thread(target=self._tell, daemon=True).start()

    def lend_line(self, pipeline):
        self._line.lend(pipeline)

    def works(self):
        """False when KDE has closed the line. Then the window of the picture is gone, too."""
        return self._line.works()

    def give_mouse_back(self):
        """The connection is gone, so the user sees the own pointer of this laptop again, also over the old picture.

        KEEP this before the end of the video. KDE keeps the pointer of a window that is gone, and this one has none.
        """
        self._line.show_pointer()

    def close(self):
        """KEEP this after the end of the video, because its window needs our line."""
        self._line.close()
        self._heard.put(END)

    def on_move(self, x, y):
        self._heard.put(("move", x / self._zoom, y / self._zoom))

    def on_button(self, code, down):
        self._press("button", code, down)

    def on_key(self, code, down):
        """KDE keeps the shortcuts that it knows. The main laptop would take a part of the others for normal typing."""
        if code in META_KEYS:
            self._meta = down
        elif not (down and self._meta):
            self._press("key", code, down)

    def on_scroll(self, axis, way):
        """Up and down is 0, to the sides is 1. The main laptop wants it the other way round."""
        self._scrolled[1 - axis] += way

    def on_wheel(self, axis, way):
        """The same for a wheel. It also comes as normal scrolling."""
        self._turned[1 - axis] += way

    def on_complete(self):
        """KDE says this after everything that belongs together."""
        if any(self._turned):
            self._heard.put(("wheel", *self._turned))
        elif any(self._scrolled):
            self._heard.put(("scroll", *self._scrolled))
        self._scrolled, self._turned = [0, 0], [0, 0]

    def on_mouse_gone(self):
        self._let_go("button")

    def on_keyboard_gone(self):
        self._meta = False
        self._let_go("key")

    def _press(self, kind, code, down):
        (self._pressed.add if down else self._pressed.discard)((kind, code))
        self._heard.put((kind, code, down))

    def _let_go(self, gone):
        """Nobody tells us anymore when the user takes the finger away."""
        for kind, code in [it for it in self._pressed if it[0] == gone]:
            self._press(kind, code, False)

    def _tell(self):
        """Tells the main laptop. It has a thread of its own, so a slow network never holds up KDE."""
        # When the connection is gone, the next one gets new ears
        with suppress(OSError):
            while True:
                try:
                    events = [self._heard.get(timeout=STILL_THERE if self._pressed else None)]
                except queue.Empty:
                    events = [("still there",)]
                while not self._heard.empty():
                    events.append(self._heard.get())
                for event in _in_short(events):
                    if event == END:
                        return
                    self._link.send(event, HAND)
                time.sleep(PAUSE)


def _in_short(events):
    """The same with only one move instead of several in a row."""
    short = []
    for event in events:
        if short and event[0] in WAYS and event[0] == short[-1][0]:
            what, x, y = short[-1]
            short[-1] = what, x + event[1], y + event[2]
        else:
            short.append(event)
    return short
