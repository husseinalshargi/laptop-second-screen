"""Moves a mouse and types over a picture. What the main laptop's part does there, the second laptop's part has to hear.

    python3 tests/real/mouse_check.py

It takes some seconds. In real life, both parts are on two laptops. Here they share one invisible desktop, so this also
runs with KDE 6.3, where pair_check.py cannot run.
"""
import os
import sys
import time
import traceback
from types import SimpleNamespace

from invisible_desktop import FOLDER, passed, run_inside, tell_kwin

sys.path.insert(0, f"{os.path.dirname(os.path.abspath(__file__))}/../..")

LEFT, SHIFT, LETTER, META = 0x110, 42, 30, 125

# Fn on some laptops, and the ninth button of a mouse
FN, NINTH = 0x1d0, 0x118
FAILED = []


def check(name, good, detail=""):
    print(f"{'ok  ' if good else 'FAIL'}  {name} {detail}", flush=True)
    if not good:
        FAILED.append(name)


def check_if_visible(name, visible):
    """Looks if somebody in front of the screen sees the mouse.

    The invisible desktop of KDE 6.3 cannot take the pictures for this. That only works on a real one.
    """
    if kde_version() >= (6, 4):
        check(name, wait_until(lambda: pointer_is_visible() == visible, 3))


class Both:
    """The hand of the main laptop, and the ears of the second one over a picture."""

    def __init__(self):
        # KDE does not know this program, and for such ones the name is empty
        whole_desktop.start().allow_control("")
        pipeline.prepare()
        self.heard = []
        link = SimpleNamespace(send=lambda event, _kind: self.heard.append(list(event)))
        self.ears = Ears(link, [1920, 1080], [1920, 1080])
        picture = ["videotestsrc is-live=true pattern=black", "video/x-raw,width=1920,height=1080,framerate=5/1",
                   "waylandsink name=screen fullscreen=true"]
        self.player = pipeline.start(picture, before=self.ears.lend_line)
        wait_until(lambda: pipeline.has_picture(self.player, "screen"))
        self.start()

    def start(self):
        self.hand = Hand(SimpleNamespace(recall=lambda name: "", remember=lambda name, text: None))

    def do(self, *events):
        """Returns what the second laptop hears."""
        self.heard.clear()
        for event in events:
            self.hand.do(event)

            # Several moves in a row would come as one
            time.sleep(0.05)
        wait_until(lambda: len(self.heard) >= len(events), 2)
        return [event for event in self.heard if event != ["still there"]]

    def stop(self):
        self.hand.close()
        pipeline.stop(self.player)
        self.ears.close()


def run_checks(both):
    check("KDE gives the main laptop a mouse", wait_until(lambda: both.do(["move", 1, 0]), 20))
    tell_kwin("workspace.activeWindow = null;")
    way = [["move", -3000, 0], ["move", -30, 12.5]]
    check("the second laptop hears how far the mouse moves", both.do(*way) == way, both.heard)
    check("also when its own pointer is at the edge", mouse()[0] == 0, mouse())
    both.do(["move", 700, 100])
    click = [["button", LEFT, True], ["button", LEFT, False]]
    check("a click", both.do(*click) == click, both.heard)
    typed = [["key", SHIFT, True], ["key", LETTER, True], ["key", LETTER, False], ["key", SHIFT, False]]
    check("and keys", both.do(*typed) == typed, both.heard)
    strange = [["key", FN, True], ["key", FN, False], ["button", NINTH, True], ["button", NINTH, False]]
    check("also strange ones", both.do(*strange) == strange, both.heard)
    check("but not Meta", both.do(["key", META, True], ["key", META, False]) == [], both.heard)
    turned = [["scroll", 0, 7.5], ["scroll", -3, 0], ["wheel", 0, 120], ["wheel", -240, 0], ["wheel", 0, -30]]
    check("scrolling with a touchpad and with a wheel", both.do(*turned) == turned, both.heard)

    def goes_to_the_monitor():
        both.do(["move", 5000, 0])
        return mouse()[0] >= 1920

    check_if_visible("nobody sees the pointer of the second laptop over the picture", False)
    check("it does not go to the monitor beside the picture", not goes_to_the_monitor(), mouse())
    both.do(["key", LETTER, True], ["button", LEFT, True])
    both.hand.close()
    pressed = ["key", LETTER, False], ["button", LEFT, False]
    check("nothing stays pressed when the main laptop's part ends",
          wait_until(lambda: all(event in both.heard for event in pressed)), both.heard)

    # The same happens when the user looks at a text terminal
    both.start()
    check("the mouse can go and come back", wait_until(lambda: both.do(["move", 1, 0]), 20))
    check_if_visible("and its pointer is still hidden", False)

    # The connection is gone, but the old picture is still there
    both.ears.give_mouse_back()
    check_if_visible("then the user sees it again", True)
    check("after the end, it can go everywhere", wait_until(goes_to_the_monitor), mouse())

    # KDE does that after a request that is not allowed
    check("KDE has never closed the app's line", both.ears.works())


if __name__ == "__main__":
    if not FOLDER:
        sys.exit(None if run_inside(__file__, screens=2) else "NOT PASSED")
    import whole_desktop
    from whole_desktop import mouse, pointer_is_visible, wait_until

    from laptop_second_screen.dbus import kde_version
    from laptop_second_screen.main_laptop.hand import Hand
    from laptop_second_screen.second_laptop.ears import Ears
    from laptop_second_screen.video import pipeline
    try:
        both = Both()
        run_checks(both)
        both.stop()
        if not FAILED:
            passed()
    except Exception:
        traceback.print_exc(file=sys.stdout)
    finally:
        whole_desktop.stop()
