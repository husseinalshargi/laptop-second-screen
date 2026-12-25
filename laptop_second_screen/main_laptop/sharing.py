"""One connection on the main laptop: opens the extra screen and sends its picture until something ends it."""
import socket
import time

from gi.repository import GLib

from .. import NEW_SETTINGS, STOP, log
from ..dbus import wait_for
from ..kde.screens import possible_size
from ..network.link import PICTURE, PROTOCOL, SILENCE
from ..settings import SetupProblem, others_may_click
from ..status import ON, tell
from ..video import encoders
from ..video.pipeline import FULL_COLOUR, H264, H265, Gst, has_picture, problem_with, start, stop
from .portal import PermissionDenied

STOPPED = "stopped"
CHANGED = "the settings have changed"
ENDED_BY_USER = "the user stopped sharing in KDE"


def share(laptop, link, screen, broken):
    """Shares the extra screen until something ends it, and returns the reason. The screen itself stays open.

    `broken` has the names of the encoders that never worked. This adds to it.
    """
    NEW_SETTINGS.clear()

    # The second laptop tells its version, its screen size and the kinds of video it can show
    hello = link.next_message(SILENCE)
    if hello.get("protocol") != PROTOCOL:
        raise RuntimeError("Both laptops need the same version of the app.")
    laptop.remember("address", link.address)
    laptop.meet(hello.get("name"))
    size = possible_size(hello.get("screen"))
    able = hello.get("kinds")
    kinds = [kind for kind in (FULL_COLOUR, H265, H264) if isinstance(able, list) and kind in able]
    encoder = _pick_encoder(laptop, link, kinds, broken)

    screen.open(size, link)
    hand = screen.hand(others_may_click())
    if hand:
        link.on_hand = hand.do
    recorder = maker = None
    try:
        # Tell the second laptop what is coming, and wait until it is ready
        link.send({"kind": encoder.kind, "name": socket.gethostname(), "size": size, "control": hand is not None})
        link.next_message(10)

        recorder = _start_recording(link, screen, encoder, size)
        maker = start(encoders.encode(encoder, size, laptop.settings()["max_mbit"]))
        log(f"second screen is on: {laptop.settings()['name']} at {link.address}, {size[0]}x{size[1]}, {encoder.name}")
        tell(ON, f"{size[0]} x {size[1]}, {encoder.name}")
        return _send_pictures(link, screen, recorder, maker, encoder, size)
    except (GLib.Error, RuntimeError):
        if not link.pictures:
            # Maybe the user has stopped it in KDE in this moment
            if screen.has_ended():
                raise PermissionDenied from None

            # It never worked with this encoder, so use the next one on the list from now on. The one from last time
            # gets a second chance, because then it was maybe something else, like a crash of KDE.
            if encoder.name == laptop.recall("encoder"):
                laptop.remember("encoder", "")
            else:
                broken.add(encoder.name)
        raise
    finally:
        if hand:
            # KEEP this order. The connection still lives for a moment, and what goes down then would stay down.
            link.on_hand = lambda event: None
            hand.let_go()
        if link.pictures:
            laptop.remember("encoder", encoder.name)
        stop(recorder, maker)


def _start_recording(link, screen, encoder, size):
    """Returns a recorder that has its first picture already.

    KEEP the second try. A few seconds after a break, PipeWire puts the extra screen to sleep. A recorder that starts in
    exactly this moment never gets a picture, and nobody tells it.
    """
    for _ in range(3):
        link.beat()

        # KEEP this right before the start. PipeWire uses the numbers of its parts again, so the number of a screen that
        # is gone can already be something else.
        if _ended_by_user(screen):
            raise PermissionDenied
        recorder = start(encoders.capture(encoder, size, screen.node))
        end = time.monotonic() + 2
        while time.monotonic() < end and not STOP.is_set():
            if has_picture(recorder, "out"):
                return recorder
            time.sleep(0.01)
        problem = problem_with(recorder)
        stop(recorder)
    raise RuntimeError(problem or "KDE sends no pictures")


def _pick_encoder(laptop, link, kinds, broken):
    encoder = encoders.choose(kinds, broken, laptop.recall("encoder"), meanwhile=link.beat)
    if encoder:
        return encoder

    # Nothing is left. Start again with the full list, because the trouble may be over.
    if broken:
        broken.clear()
        raise RuntimeError("No video encoder works at the moment.")
    raise SetupProblem(f"no encoder on this laptop can make {' or '.join(kinds)}, see Problems in the README")


def _send_pictures(link, screen, recorder, maker, encoder, size):
    """Takes a picture, encodes it and sends it, again and again."""
    new, raw, encoded = recorder.get_by_name("out"), maker.get_by_name("in"), maker.get_by_name("out")
    last = None
    while not STOP.is_set():
        link.beat()
        if _ended_by_user(screen, recorder, maker):
            return ENDED_BY_USER
        if NEW_SETTINGS.is_set():
            return CHANGED
        if not link.has_room(0.2):
            continue

        # Wait a moment for a new picture. There is none when nothing changed on the screen.
        picture = new.try_pull_sample(Gst.SECOND // 5) or last
        if not picture:
            continue

        # KEEP this. Some H.264 decoders hold one picture back until the next one arrives.
        # So when the screen goes still, send the last picture once more.
        last = picture if encoder.kind == H264 and picture is not last else None
        raw.push_sample(picture)

        # KEEP this. KDE has only about three pictures to draw into, and it needs this one back.
        del picture

        result = encoded.try_pull_sample(3 * Gst.SECOND)
        if not result:
            raise RuntimeError(problem_with(maker) or "the encoder did not answer")
        link.send(encoders.picture_bytes(encoder, size, result), PICTURE)
    return STOPPED


def _ended_by_user(screen, *pipelines):
    """True when the user stopped sharing in KDE. Raises RuntimeError when something broke."""
    if screen.has_crashed():
        raise RuntimeError("a part of KDE or PipeWire has crashed")
    if screen.has_ended():
        return True
    problem = problem_with(*pipelines)
    if not problem:
        return False

    # When the user stops sharing, the pictures may break off a moment before KDE says so
    if wait_for(screen.has_ended, 1):
        return True
    raise RuntimeError(problem)
