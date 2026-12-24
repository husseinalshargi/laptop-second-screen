"""One connection on the main laptop: creates the extra screen and sends its picture until something ends it."""
import socket

from gi.repository import GLib

from .. import STOP, log
from ..dbus import wait_for
from ..kde.screens import possible_size
from ..network.link import PICTURE, PROTOCOL, SILENCE
from ..settings import SetupProblem
from ..status import ASKING, ON, tell
from ..video import encoders
from ..video.pipeline import H264, Gst, problem_with, start, stop
from .extra_screen import ExtraScreen

STOPPED = "stopped"
ENDED_BY_USER = "the user stopped sharing in KDE"


def share(laptop, link, bus, broken):
    """Shares an extra screen until something ends it, and returns the reason.

    `broken` has the names of the encoders that never worked. This adds to it.
    """
    # The second laptop tells its version, its screen size and the kinds of video it can show
    hello = link.next_message(SILENCE)
    if hello.get("protocol") != PROTOCOL:
        raise RuntimeError("Both laptops need the same version of the app.")
    laptop.remember("address", link.address)
    laptop.meet(hello["name"])
    size = possible_size(hello["screen"])
    encoder = _pick_encoder(laptop, link, hello["kinds"], broken)

    # KDE asks for permission here the first time
    if not laptop.recall("permission"):
        tell(ASKING)
    screen = ExtraScreen(laptop, bus, link)
    recorder = maker = None
    try:
        # Tell the second laptop what is coming, and wait until it is ready
        link.send({"kind": encoder.kind, "name": socket.gethostname()})
        link.next_message(10)

        recorder = start(encoders.capture(encoder, size, screen.fd, screen.node))
        maker = start(encoders.encode(encoder, size, laptop.settings()["max_mbit"]))
        log(f"second screen is on: {hello['name']} at {link.address}, {size[0]}x{size[1]}, {encoder.name}")
        tell(ON, f"{size[0]} x {size[1]}, {encoder.name}")
        return _send_pictures(link, screen, recorder, maker, encoder, size)
    except (GLib.Error, RuntimeError):
        # It never worked with this encoder, so use the next one on the list from now on
        if not link.pictures:
            broken.add(encoder.name)
        raise
    finally:
        if link.pictures:
            laptop.remember("encoder", encoder.name)
        stop(recorder, maker)
        screen.close()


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


def _ended_by_user(screen, recorder, maker):
    """True when the user stopped sharing in KDE. Raises RuntimeError when something broke."""
    ended, problem = screen.has_ended(), problem_with(recorder, maker)
    if not ended and not problem:
        return False

    # When the user stops sharing, KDE says so and the pictures break off too, but not at the same moment.
    # When only one of them happens, something broke. So wait up to a second for the other one.
    def both():
        nonlocal ended, problem
        ended = ended or screen.has_ended()
        problem = problem or problem_with(recorder, maker)
        return ended and problem

    if wait_for(both, 1):
        return True
    raise RuntimeError(problem or "KDE ended the extra screen")
